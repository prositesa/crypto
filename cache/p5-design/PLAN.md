PHASE 5 ORDER MANAGEMENT AND RECONCILIATION: IMPLEMENTATION PLAN
Planner, 2026-10-15, HEAD f3d76a2 plus the port's uncommitted tree. Read-only run: this file is the only file written; no git write, no network request, no key, no signed request, no order.

Sources merged: the five investigator reports of this run (requirements, Binance order mechanics, architecture, reliability, test strategy). Exchange facts carry the investigators' evidence tags (DOC with the page, LIVE with the measurement, UNVERIFIED with the reason). I did not fetch them again. Where I checked the tree myself, the fact is marked LIVE-TREE.

========================================================================
0. WHAT I CHECKED MYSELF BEFORE MERGING (LIVE-TREE, 2026-10-15)
========================================================================

Tree and gate:
- Port chunk A is still running. scripts/linux_gate.py, scripts/linux_ledger.json, scripts/linux-runner.Dockerfile, tests/unit/scaffold/test_linux_gate.py and tests/unit/store/test_volume.py are untracked. .cache/linux-gate holds runs L1 to L5.
- The agreed order of work is: port A, then Phase 4 chunk A, then Phase 4 chunk B, then port B, then port C, then Phase 5. So when Phase 5 starts these all exist: the strict gate (the ledger is deleted in L7), the file vault (L6), the core service on core.sock (L8), the supervisor and wrappers (L9), the release channel (L10), and the early portal (L12).

Phase 5 packages hold only a docstring today:
- src/trader/execution: "ExecEngine, OMS and Guard: the only order path ... Filled in: Phase 5 (AR-P-05)".
- src/trader/recon: Phase 5.
- src/trader/adapters/sim: Phase 5.
- src/trader/bus: Phase 3, plus "durable outbox with Phase 5".
- src/trader/admin: "Phase 5 (AR-P-05, Audit, minimal AdminApi)". The package itself stays docstring-only; only its named sub-packages hold code.
- src/trader/adapters/paper: "PaperBroker: virtual account for the PAPER and SHADOW books ... Filled in: Phase 13". The SHADOW wording is void.

Scope tripwire (tests/architecture/rules/scope.py):
- LATER_PHASE_CLASSES includes ExecEngine, OMS, Guard, Recon, SimExchange, EmergencyJournal, Timers, Bus, Audit, AdminApi and PaperBroker.
- TRADE_VERBS x TRADE_NOUNS, BULK_VERBS and SETTING_PHRASES (leverage, margin type, position mode, multi assets) catch every order-shaped name.
- SCOPE-STREAM catches:
  - the strings listenKey, user-data stream, /private, ws-fapi and algoOrder.;
  - the HTTP write verbs POST, PUT, DELETE and PATCH;
  - the paths v1/order, batchOrders, allOpenOrders, leverage, marginType, countdownCancelAll, algoOrder and positionMargin.
- RESTRICTED_GRANT_RULES = {SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER, SCOPE-STREAM}.
- Grant(path, rule, detail, document, reason) matches a finding exactly.
- test_tripwires.py has three guards:
  - zero raw SCOPE-STREAM findings;
  - "only Phase 2 rows use restricted rules", compared by identity;
  - "nothing that trades".
  Port tasks L6-L12 and Phase 4 add rows and shift the line numbers. Phase 5 must match by content.

Import contracts (tests/architecture/rules/contracts.py) NOT_YET_ENFORCED rows owned by Phase 5:
- the private stream / listenKey allow-list;
- EX-T06 / RC-14 (dispatch and the emergency controller import neither Store nor OMS);
- AR-R-01-ENG scope;
- AR-R-01-IND scope (ADMIN client schemas in L0);
- AR-B-03 / AR-B-04 channels (the ADMIN half is Phase 5; the TOOL half is Phase 6).
Phase 4 R0 adds the row "Guard never imports trader.risk" (Phase 5).

Outcome classifier (src/trader_domain/outcomes.py):
- OutcomeClass has 7 members. NOT_SENT is reserved for "the phase that owns writes", to be appended last.
- -5028 is AUTH_OR_CLOCK. -4116 is STATE_CONFLICT.
- 503 is split by message: "service unavailable" gives RETRYABLE_FAILURE; "unknown error..." gives INDETERMINATE; any other text gives INDETERMINATE.
- Documented rejects outside the 7.2 families give INDETERMINATE.

Configuration:
- deferred.py holds the Phase 5 rows: exec.*, protect.*, deadman.*, exec.ejournal.* and recon.poll_s.api_permissions.
- It also holds protect.preplace.* (inert, UNPROVEN), protect.watch.* (owner 19), paper.* (owner 13) and runtime.* (owners 17-20).
- Phase 4 R1 removes exec.intent.ttl_s and exec.risk.max_verdict_age_ms from deferred.py and registers them.
- Already registered: exec.recv_window_ms 5000, rate.ip_weight_fraction 0.5, rate.order_fraction 0.5 ("read by Phase 5"), time.offset_alarm_ms 500, stream.rotate_after_h 23, stream.silence_abort_s 15 (the public canary).

posture.py:
- CodeConstants still holds Rung.OBSERVE / ceiling SHADOW and margin_type "ISOLATED". Both are void (RULES-PRECEDENCE void row 3; readme row 95).
- live_authorized_at_start=False is the D-15 source.

Dependencies: deps/locks/core.lock pins sqlalchemy 2.1.3, alembic 1.20.0, httpx2/httpcore2 2.13.1, websockets 17.2 and pydantic 2.13.5. ARCHITECTURE AR-T-03 allows SQLAlchemy Core and Alembic; it does not require them.

Phase 4 plan (.cache/p4-design/PLAN.md) gives Phase 5 these types:
- TradeIntent, RiskVerdict, ApprovedOrderIntent (verify(), valid_until, target_leverage, target_margin_type, stop plan) and RiskBook {BACKTEST, SIMULATION, PAPER, LIVE};
- LiveStage {CONTROLLED, FULL} and TimeInForce {GTC, IOC, FOK, GTX} (no GTD);
- AccountState, OperatingFacts, LiveAuthorization;
- the Protocols AccountReader, RiskStore, AuditSink and RiskGate (evaluate, dry_run, recheck);
- ReservationLedger, KillCommand {CANCEL_ENTRIES, FLATTEN}, the trips including EXCHANGE_FAULT ("Phase 5 inputs") and USER_STOP;
- reduce_only_valid and check_setting_change;
- D-15 (LIVE needs the live lock plus a LiveAuthorization bound to a LIVE_CONFIRMED set);
- D-01 (durable books start UNRESTORED until Phase 5 restores them).

User decisions recorded after the reports started (docs/spec/readme-answers.md rows of 2026-10-15; Linux plan AMENDMENT 4). They are folded in below:
- "Live account like Binance, no simulated balance shown": the portal shows only his real account, with account changes pushed from the user-data stream from Phase 5. Paper stays internal validation.
- "Manual trading page and every Binance pair": every manual order goes through the same Risk Engine and the same order manager as the AI's. Manual orders are possible only after GO LIVE. Recommended default: a symbol with a manual position or order is locked for the AI.
- "The bot trades every pair": all-market scanner (Phase 10), a maximum slippage on entry, and no market order into a thin book.
- "AI brain connected early": "as soon as Phases 4 and 5 exist its decisions become orders automatically, paper first, then live after the M§77 confirmation".

========================================================================
1. CONFLICTS BETWEEN THE REPORTS AND HOW THEY ARE RESOLVED
========================================================================

C-01 Client order id form
- Positions:
  - random "<role3>-<ULID>" from requirements, architecture, the testing report's TR-02 and GL D-26/EX-11;
  - deterministic SHA-256 of the dispatch key, from the reliability report;
  - derived from the approval hash, from the order-mechanics report.
- DECISION: deterministic.
  - Form: cid = role3 + book letter + 2-digit attempt + "-" + the first 26 Crockford base32 characters of SHA-256(canonical {v:1, ti, revision, purpose, attempt, slice, venue, book}).
  - That is 33 characters, inside the DOC regex ^[\.A-Z\:/a-z0-9_-]{1,36}$.
- Reasons:
  - (a) A restart that re-derives a dispatch can never mint a second id.
  - (b) After a lost commit, Recon recomputes the candidate ids of a surviving intent and queries each by id BEFORE any dispatch.
  - (c) No entropy seam is needed. The test strategist's toy found the "in-memory counter reuses an id after a crash" bug class, and determinism removes that class.
- What determinism does NOT give:
  - DOC: newClientOrderId is "unique among OPEN orders", so a filled id can be accepted again.
  - Hence rule N2: an id is sent at most once, and a retry is always attempt+1.
- Roles:
  - ent add rpl red cls stp tkp trl emg bkp brc lqr xsc kfl man;
  - lqr = liquidation-buffer reduce, xsc = excess close, kfl = kill flatten, man = manual entry.
  - dmt (DEMOTION) is dropped: it served the void ceiling re-routing.

C-02 protect.verify_deadline_ms
- 3000 (deferred) against 5000 (reliability).
- DECISION: 5000.
- LIVE (laptop): fapi round trip 347-470 ms, dapi 586-615 ms. The verification join is about 3 sequential reads after the placement. The router's own round trip is UNVERIFIED (U13).

C-03 exec.http.write_timeout_ms
- 10000 against 5000.
- DECISION: 5000. Past the acceptance horizon (section 6) waiting adds nothing, and the outcome is resolved by query.

C-04 recvWindow for writes
- DECISION: a new key exec.recv_window_write_ms = 3000. Reads keep exec.recv_window_ms = 5000.
- It bounds stale execution and shortens the horizon. The margin is about 650 ms at today's LIVE figures.

C-05 EmergencyJournal
- The testing report's Q-01 asks whether to adopt it. Requirements, architecture, reliability and ARCHITECTURE AR-P-05 adopt it.
- DECISION: adopt it in Phase 5.
- Reasons:
  - M§54 safety exits must never be refused because core.db is unwritable (GL INV-20);
  - AR-P-05 names it, together with RC-FT23.
- CP-J1..J4 and EX-T01..T05/T16 enter the gate.

C-06 Which emergency and recovery tests close Phase 5
- RC 9.2 gives FT13-16, FT19, FT22-26 and FT29 to Phase 19. AR-P-05 lists RC-FT23 and the EmergencyJournal in Phase 5.
- DECISION: the Phase 5 gate holds RC-FT01..FT15, FT17..FT26 and FT28..FT31 on SimExchange, with these changes:
  - FT15 is re-expressed as a router power cut;
  - FT16 (Windows sleep gap) is void and replaced by a host-clock-jump variant of FT17;
  - FT27 needs the AI harness and moves to Phase 6.
- Phase 19 re-runs the emergency and recovery set as drills on the router, with no Phase 5 code change.

C-07 PAPER venue in Phase 5
- Requirements OQ-02 default: no. Reliability: yes. Testing Q-02: asks. The computed task: include it. User row 124: "paper first as soon as Phases 4 and 5 exist".
- DECISION: PaperVenue v1 in Phase 5.
  - It lives in trader.adapters.paper. The package docstring is re-owned as "Phase 5 (PaperVenue v1, readme row 'AI brain connected early') and Phase 13 (calibrated realism, the paper product)", and the void SHADOW wording is removed.
  - The class name is PaperVenue. The name PaperBroker stays reserved in LATER_PHASE_CLASSES for Phase 13.
  - It is internal validation only and is never shown as his balance (row 135).

C-08 Early brain decisions into PAPER
- Architecture: SIMULATION only in Phase 5. The user: paper first, automatically.
- DECISION: task E18 adds a minimal TOOL intake (tool.sock, PAPER and SIMULATION books only, LIVE refused) behind the user's yes (U3, default yes). Without his yes, E18 is skipped and the intake port stays for Phase 6.

C-09 GO LIVE verb
- Reliability: no verb until Phase 17. Architecture and testing: verb present, answering LIVE_LOCKED.
- DECISION: present. live.go shows the 8 M§77 items and checks the phrase, then answers LIVE_LOCKED while phase_gate rows 1..19 are missing (RULES-PRECEDENCE resolved 1; AR-D-04).
- Reason: this pins the human-only peer path and audit-before-effect now, and Phase 17 only wires the button.
- This is not a new user question. The live lock is decided, and readme row 135 says "the program goes LIVE only after all phases pass".

C-10 Write outcome table
- Testing Q-03 and the reliability classifier disagree on these codes: -4131, -4142, -4087, -4137, -4138, -4161 (and others such as -4135, -4140, -4141, -5040, -2023, -4183, -4184, -4402, -4403, -4192, -4088, -4109).
- DECISION: a SEPARATE classify_write_outcome with its own pinned table. The read classifier is untouched (Phase 2 behaviour).
  - Documented definitive rejects of the calls Phase 5 makes are REJECTED for writes: no freeze, no quarantine.
  - -5028 is INDETERMINATE for writes, with a clock-resync flag. BX-PROBE-16 cannot prove that it means no order.
  - -1021 stays AUTH_OR_CLOCK, a definitive refusal with no order.
  - -4116 stays STATE_CONFLICT. The OMS maps a STATE_CONFLICT on a submit to order UNKNOWN (read the working order by id).
  - -1016 (maintenance) is INDETERMINATE.
  - Any unknown code is INDETERMINATE.

C-11 COIN-M protective stops
- Architecture: refuse COIN-M entries until /dapi/v1/algoOrder is verified. Reliability and order mechanics: the CM-UM Integration Notice (DOC, C.5) documents POST /dapi/v1/algoOrder, GET /dapi/v1/openAlgoOrders and DELETE /dapi/v1/algoOrder, but the parameter page did not render.
- DECISION: COIN-M stops go through /dapi/v1/algoOrder in SIMULATION and PAPER.
  - VenueCapabilities.algo_params_verified is False for DAPI.
  - A LIVE COIN-M entry is refused (fail closed) until the lead re-reads the official parameter page before GO LIVE. LIVE is locked until Phase 19 anyway.
  - There is no documented single-algo GET and no ALGO_UPDATE on dstream, so COIN-M protection is polled every recon.poll_s.coinm_algo = 10 s per symbol with a position.

C-12 COIN-M resting entries
- LIVE: dapi timeInForce is GTC, IOC, FOK, GTX, with NO GTD.
- DECISION: COIN-M entries are MARKET (capped IOC), IOC or FOK only. GTC and GTX entries on COIN-M are refused, because they would have no exchange-side expiry.

C-13 GTX (post-only) versus GTD
- The tester wrote "GTC and GTX entries are sent as GTD". But timeInForce takes ONE value (DOC), so a GTX order cannot carry goodTillDate. Sending it as GTD would silently drop post-only.
- DECISION:
  - a GTC resting entry on USD-M is sent as GTD (goodTillDate = now + exec.entry.gtd_s, at least 600 s later per DOC);
  - a GTX entry stays GTX, with a Guard TTL (exec.entry.gtx_ttl_s = 900, cancel by id) and the entry-to-stop window recorded;
  - both are covered by the user's RD-Q-33 departure and question U2.

C-14 listenKey DELETE
- The architecture write table includes it; reliability says never.
- DECISION: never. POST and PUT only. DELETE is refused by name.
- Reason: DOC says POST returns "the active key" of the account, so a DELETE could kill the stream of a concurrent emergency-mode process.

C-15 core.sock verbs and peers
- DECISION: the architect's verb list (section 4.3).
  - The deploy uid 1003 gains exactly live.stop and emergency.stop, as an independent risk-reducing path (`ssh deploy@172.31.0.2 emergency stop`). It gets no authority verb.
  - trader uid 1000 is never allowed on core.sock.

C-16 Supervisor crash-loop emergency sweep
- Reliability and architecture: in Phase 5.
- DECISION: Phase 5 builds the seams: `core --emergency STOP|CLOSE_ALL` and heartbeat fields non_flat and last_protect_verified_ns. The supervisor auto-trigger is Phase 19 (the user-added independent watchdog, RULES-PRECEDENCE line 51).
- Reason: no real-money position of ours can exist before Phase 19 (the live lock), and the trigger belongs with the watchdog drills.

C-17 Migrations and repositories
- Options: numbered SQL scripts, or Alembic / SQLAlchemy Core.
- DECISION: numbered SQL scripts (src/trader/store/migrations/NNNN_*.sql), applied by the Store writer, one BEGIN IMMEDIATE per script, recorded in schema_migrations [A]. Repositories use parameterised SQL through the existing WriterConnection.
- Reasons:
  - the authorizer and the BEGIN IMMEDIATE / no-nesting discipline live in WriterConnection (connection.py:386-405), and a second connection layer would bypass them;
  - AR-DB-02 makes PostgreSQL a path only "on a concrete need".
- SQLAlchemy and Alembic stay unused in core in Phase 5.

C-18 Outbox retention
- runtime.bus.outbox_retention_d against AR-DB-03 rule (4).
- DECISION: no deletion in Phase 5 (append-only). Retention is decided with Phase 18/19 backups. Disk growth is measured (section 12).

C-19 Port names
- VenueReads/VenueWrites (architecture), VenueAdapter (reliability) and VenueWriter/VenueReader (testing).
- DECISION: trader_domain/venue_ports.py with VenueReads, VenueWrites, VenueEvents and the VenueCapabilities record.
- Read methods avoid trade-verb names (working_orders, not open_orders). Write methods keep explicit trade names and live only in granted files, which is what the tripwire is for.

C-20 Order state names
- Reliability used INTENT_LOCAL, SUBMITTED, ACKNOWLEDGED, CANCEL_REQUESTED and NOT_SENT.
- DECISION: the GLOSSARY 2.11 names: CREATED, SENT, ACKED, PARTIALLY_FILLED, FILLED, CANCELED, EXPIRED, REJECTED, TRIGGERED, UNKNOWN, ABSENT. These sets are append-only.
  - "Cancel requested" is the attribute pending_op = CANCEL.
  - "Not sent" is REJECTED with outcome_class NOT_SENT.

C-21 Self-trade prevention mode
- Documented defaults conflict: EXPIRE_MAKER on New Order, NONE on Algo and Batch.
- DECISION: always send it explicitly.
  - Entries: EXPIRE_TAKER. Our entry dies rather than the user's own resting order.
  - Reduce-only, protective and emergency orders: EXPIRE_MAKER, so the close proceeds even if it crosses a resting order of the same account.
  - Whether STP acts on a triggered algo order is UNVERIFIED.

C-22 Stop cover
- DECISION (reliability): try WHOLE_POSITION first (algo STOP_MARKET closePosition=true, no quantity, no reduceOnly). On a definitive -4137 or -4138 (the documented rule contradicts itself, BX-ALG-06), fall back inside the deadline to QUANTITY cover (reduceOnly=true, quantity = confirmed fill, resized after each fill). The result is persisted per venue.

C-23 Kill switch and emergency cancel
- The order-mechanics report proposed DELETE allOpenOrders plus algoOpenOrders.
- DECISION: by client id only, after listing both stores.
- Reasons:
  - the account is shared with his own app orders (foreign orders, BX-STR-08);
  - the algo scope of allOpenOrders is UNVERIFIED (BX-CXL-02);
  - BX-DC-09.

C-24 M§24 ("must not depend solely on the PC") versus resting entries
- DECISION: keep the user's RD-Q-33 for PAPER and SIMULATION. Ask again before CONTROLLED LIVE (U2).
- The entry-to-stop window is measured and stored on every trade and printed in the GO LIVE package (RD-Q-33 note).

C-25 A liquidation of our position
- DECISION: an EXCHANGE_FAULT trip input (entries wait for a HUMAN RESUME). The user confirms it in U7.
- Reason: with protective stops in place, a liquidation means protection failed.

C-26 TWAP default
- DECISION: built and tested now, enabled for the SIMULATION and PAPER books only (exec.twap.books).
- Reason: RULES-PRECEDENCE requires every added technique to pass validation before any real-money use (M§52, M§53).

C-27 Owner of the maximum-slippage bound
- Requirements OQ-06 asks; user row 140 lists "a maximum slippage on entry" among the user-owned safety limits.
- DECISION: exec.entry.max_slippage_bps.<family>, class H, AI NEVER, accepting HUMAN rows only (the same rule as risk.limits under P4 D-23).
- Reason: it is user-owned without changing the Phase 4 RiskLimitSet or its hash.
- It never applies to reduce-only, protective or emergency closes.

C-28 FakeBinance versus SimExchange
- DECISION: both.
  - FakeBinance (tests/contract/venue) is an independent wire model sharing no code with src. It checks the real BinanceTradeFace.
  - SimExchange is the product SIMULATION venue. It shares the pure VenueCore with PaperVenue.

C-29 Splitting Phase 5 around the port
- Architecture proposed P5a/P5b around L8/L12.
- DECISION: not needed, because Phase 5 starts after port chunk C. The task order still runs L0, store, venues, engines, authority, service.

C-30 Manual orders (row 136)
- DECISION:
  - Phase 5 builds the manual intake port (origin MANUAL, client-id role man) and the symbol lock (exec.manual.symbol_lock = true);
  - the AI never sends any intent on a MANUAL-owned symbol (RISK.SYMBOL_LOCKED_MANUAL), and Guard still protects that symbol;
  - the portal order verb arrives with the Phase 17 Trade page, and manual orders work only after GO LIVE (U4).

C-31 Live account feed (row 135)
- DECISION: Phase 5 publishes the read verbs account.snapshot and account.subscribe on core.sock, fed by the user-data stream and reconciled reads. The early portal cards switch to them in E17.

C-32 Deferred keys that are not Phase 5
- protect.preplace.* stays deferred: the armed stop is UNPROVEN and no code path is built.
- protect.watch.* stays with Phase 19.
- runtime.* rows stay with their owners.
- paper.* rows move to Phase 5 (C-07).
- sim.* stays deferred: SimExchange takes an explicit SimSettings object, not configuration.

C-33 Numbering
- The audit log is M§64. M§63 is the AI decision log. Phase 5 writes the audit chain (M§64) and the execution side of the decision linkage (M§63).

C-34 Private-stream silence
- stream.silence_abort_s = 15 is the PUBLIC canary.
- A user stream can be silent for hours with no activity, so silence is judged on ping/pong frames: the new key stream.user.silence_s = 200 (the server pings every 3 minutes).

C-35 Rate governance
- DECISION: one governor per account across fapi and dapi. Lanes: PROTECT (never throttled locally), EXEC, RECON, DATA.
- Evidence:
  - DOC CM-UM notice A.3: one IP pool of 2400/min and order pools of 1200/min and 300/10 s for both venues;
  - LIVE: one shared x-mbx-used-weight counter, seen by two investigators.

C-36 Write licence levels
- The architect bound the production write transport to a token requiring BOTH the live lock and a LiveAuthorization. But D-15 requires protection and reduce-only management of LIVE positions to continue after a restart, when live_authorized is false.
- DECISION: two levels.
  - LiveLockOpen (phase_gate rows 1..19 passed): needed to build ANY production write target. Without it there is zero production write, protective ones included. Before Phase 19 none of our positions exists, so nothing needs protecting.
  - LiveAuthorization (M§77 plus GO LIVE, held in memory, per boot): checked per dispatch by LiveGate, for RISK-INCREASING LIVE intents only.

C-37 live_authorized persistence
- The reliability schema had a live_state table with a live_authorized column.
- DECISION: no such column.
  - live_authorization rows are an audit history (lva_ id, hashes, voided_at).
  - AuthorityState is built in memory with live_authorized = False and takes no Store. A static test pins this (D-15, SC-D09).

C-38 Income reads
- DOC change log: from 2026-10-16, GET /fapi/v1/income drops `page`.
- DECISION: page by startTime/endTime windows everywhere, including the H5-08 day-start rebuild.

========================================================================
2. ARCHITECTURE
========================================================================

Layers (AR-R-01: engines never import adapters; the ports live in L0, as Phase 3 and Phase 4 did).

L0, pure, in src/trader_domain (no I/O, no clock read, Decimal money):
- exec_ids.py: ClientIdRole, BookLetter, DispatchPurpose, DispatchKey, client_id(), OWN_CLIENT_ID_RE, classify_client_id() -> Ownership {OWN, FOREIGN, EXCHANGE_LIQUIDATION, EXCHANGE_ADL, EXCHANGE_SETTLEMENT}.
- venue_models.py: the request and snapshot records, VenueResult, VenueCapabilities.
- venue_ports.py: VenueReads, VenueWrites, VenueEvents, and the DispatchToken type.
- exec_machine.py: the order, algo, intent and trade transition functions, plus evidence precedence.
- exec_plan.py: ApprovedOrderIntent to DispatchPlan; local validation; time-in-force mapping; slippage cap; TWAP schedule; system intents.
- exec_journal.py: DispatchRecord, the JournalSink Protocol, the EmergencyJournal row model and hash chain, pure replay and merge.
- recon_model.py: ReadSet, compare(), the protection join, verdicts, the drift decision table, the repair plan, and the AccountState builder.
- user_events.py: normalised user-data events.
- venue_core.py: the pure matching / margin / liquidation / funding core shared by SimExchange and PaperVenue (trader_lab may import it, AR-R-01).
- admin_wire.py and tool_wire.py: frozen wire schemas for core.sock and tool.sock (AR-R-01-IND).
- outcomes.py: OutcomeClass.NOT_SENT appended; classify_write_outcome added.

Application layer:
- trader.execution:
  - engine.py: class ExecEngine;
  - dispatch.py: ExecEngine.dispatch, the emergency-capable core, importing trader_domain only;
  - oms.py: class OMS, the only writer of trading state;
  - guard.py: class Guard;
  - emergency.py: protect_all, close_all, cancel_entries;
  - ejournal.py: class EmergencyJournal;
  - volatile.py;
  - emergency_config.py;
  - rate.py: class RateGovernor;
  - intake.py: class IntentIntake, origins AI, MANUAL and SYSTEM.
- trader.recon:
  - recon.py: class Recon;
  - recovery.py: the start sequence;
  - account.py: the AccountReader handed to Phase 4.
- trader.bus: outbox.py (class Bus) and timers.py (class Timers, one monotonic deadline heap, AR-E-01).
- trader.sys.control: a new sub-package with AuthorityState, LiveGate, the GO LIVE package, STOP LIVE and the emergency mode entry.
- trader.admin.api: class AdminApi, the core.sock write and read verbs.
- trader.admin.audit: class Audit, the hash chain, the anchor and the EJ_REPLAY merge.
- trader.store:
  - migrations/ and migrate.py;
  - repos/ (repository modules);
  - journal_db.py (class DbJournal, which implements the L0 JournalSink and is injected);
  - writer_thread.py.
- trader.sys.service (the L8 composition root): builds everything; the only place that constructs BinanceTradeFace.

Adapters:
- trader.adapters.base.transport:
  - HttpMethod gains POST, PUT and DELETE;
  - TransportSettings gains write_targets (frozenset of (method, origin, path), empty by default) and stream_session_targets (also empty by default);
  - writes always go on a fresh connection.
- trader.adapters.binance:
  - trade_endpoints.py: the WRITE_TABLE;
  - trade_face.py: class BinanceTradeFace (VenueWrites, fapi and dapi);
  - recon_reads.py: class BinanceReconReads (VenueReads, the new signed GETs);
  - user_stream.py: the listenKey lifecycle and the private connections;
  - parse_trade.py;
  - license.py: LiveLockOpen.
  - The pinned BinanceAdapter, ExchangeAdapter, READ_METHODS, AdapterCapabilities READ_ONLY and ReadOnlyAdapterView do not change.
- trader.adapters.sim: class SimExchange.
- trader.adapters.paper: class PaperVenue.

Path of an order:
1. An intent arrives through IntentIntake: AI through tool.sock (E18) or later the ToolGateway; MANUAL from the Phase 17 Trade page; SYSTEM from Guard, emergency or recon repairs.
2. Risk-increasing intents go to RiskEngine.evaluate (Phase 4). The result is a RiskVerdict plus an ApprovedOrderIntent. Reduce-only system intents use reduce_only_valid only, and Guard never imports trader.risk.
3. ExecEngine.dispatch takes the symbol lock and runs the preconditions:
   - LiveGate for the LIVE book;
   - entry gate, freeze, quarantine and manual lock;
   - RiskGate.recheck when needed;
   - the settings preconditions.
4. tx1 RESERVE (fsync), then sign, then tx2 MARK_SENT (fsync), then the bytes leave through VenueWrites.
5. The outcome is classified. One transaction then writes:
   - the state;
   - the evidence;
   - the fills;
   - ReservationLedger.apply_fill;
   - the audit row;
   - the outbox event.
6. On the first fill, protection is placed and verified (Guard, INV-01).
7. The ExecutionReport carries exchange-verified state only (null when unknown).

Process and files on the router (uids from the Linux plan L9):
- core (uid 1001) is the only process with the vault key and the signer.
- Files:
  - /data/state/core.db (WAL, synchronous=FULL);
  - /data/state/paper.db (NEW, synchronous=FULL);
  - /data/state/emergency/<boot_id>.ejl (preallocated, fsync per row);
  - /data/state/emergency/ec.a.json and ec.b.json (the emergency configuration: names and settings only, never a secret; mode 0600 under core 0700);
  - run_dir/core.sock (portal 1002, deploy 1003, root 0);
  - run_dir/tool.sock (E18 only; trader 1000; PAPER/SIM verbs only);
  - run_dir/core.alive (heartbeat; gains non_flat and last_protect_verified_ns).
- nvme1 (ext4) is the only disk. A database on USB is refused (Linux plan AMENDMENT 3).

========================================================================
3. STANDING LAWS AND THE GATE (every engineer, every task)
========================================================================

Start conditions:
- S1: the user approves STARTING the Phase 5 implementation.
- S2: Phase 4 (R0-R14, H1-H4, verifier) and port chunks B and C (L6-L12, H1-H3, V) are accepted GREEN by the lead. The ledger is gone (L7), so GREEN means strict.
- S3: no other implementation run on the tree at the same time. Whether two linux_gate runs can coexist is UNVERIFIED, and every Phase 5 task edits shared tripwire files.
- S4: the user's yes on the new exchange surfaces (U1) before E7. Without it, E0-E6 and E10 may run, and the lead stops before E7.

Gate:
- Each task ends with `C:/Python314/python.exe -I scripts/linux_gate.py gate --label P5-E<n>` GREEN.
- Hardening tasks use P5-H<n>; the verifier uses P5-V.
- Add `linux_gate.py arm64 --label ...` for every task touching store, journal, transport, signing, the service or deploy (E4, E5, E7, E8, E9, E16, E17, E18, E19).
- Add `linux_gate.py container --label ...` for core.sock, tool.sock, the emergency mode or the supervisor (E16, E17, E18, E19).
- If the gate cannot run (image missing, exit 3): STOP and return complete=false with the reason. Never use a Windows gate. A laptop pytest run never counts.
- ARM64_SPOT_TESTS is append-only. Add:
  - the journal sink suite;
  - the EmergencyJournal fsync / torn-tail tests;
  - the write-transport contract;
  - the signed-write test;
  - test_crash_kill.py.

Laws:
- Git and the tree:
  - no git writes; the lead commits only when the user asks;
  - never revert, stash, reset or clean;
  - append to shared tables and match them by content, never by line number.
- Scratch and dependencies:
  - scratch only under .cache/p5-impl/<task>/;
  - no downloads; no new dependency; no version bump.
- No real order, ever:
  - no test, script or run sends a request to a production or testnet host with a key;
  - every write in every test goes to the in-memory FakeBinance, the loopback FakeBinance server, SimExchange or PaperVenue;
  - no demo or testnet host or key (AR-DEMO-01);
  - the public network only through `linux_gate.py run` for a user-requested public check.
- LIVE stays unreachable:
  - the production write transport is built only with LiveLockOpen, and that cannot exist before phase_gate rows 1..19;
  - a LIVE risk-increasing dispatch needs LiveGate (section 4.2);
  - a test may use a test-only LiveWriteLicense against fake venues only (a static rule keeps it under tests/).
- No withdrawal, transfer, wallet, Spot, Margin or Options code:
  - the endpoint pin refuses by name: /sapi writes, transfer, withdraw, positionMargin, positionSide/dual POST, multiAssetsMargin POST, batchOrders, allOpenOrders, algoOpenOrders DELETE, countdownCancelAll and listenKey DELETE;
  - the WebSocket API order host (ws-fapi, ws-dapi) is not used.
- No AI provider call in Phase 5 (E18 receives intents; it calls nothing). No free text drives an order. No bench.* import, field or string.
- Names: an order-shaped def, class, call or import name (scope.py TRADE/BULK/SETTING rules) only in a file with an exact PHASE_5_GRANTS row. Reads use working_orders, working_algos, order_by_client_id, positions, fills_since and similar names.
- Arithmetic and determinism:
  - Decimal with explicit contexts;
  - quantities ROUND_DOWN to the step; stops and triggers rounded toward the entry;
  - no float money;
  - no random, no uuid, no os.urandom in trader.execution, trader.recon, trader.sys.control and the L0 exec modules (client ids are deterministic);
  - time only from the injected clocks (trader_domain.clock; the exchange-corrected clock for the day boundary and acceptance horizons; monotonic for deadlines);
  - no time.sleep (TID251), no sleep loop; deadlines through Timers.
- Fail closed:
  - UNKNOWN is never success, and an unknown enum value is UNKNOWN;
  - a missing input on a risk-increasing path refuses with a code;
  - an exception never escapes dispatch, recon or a Guard job;
  - `except BaseException` and bare `except` are banned in trader.execution, trader.recon and trader.sys.control (static rule), so a simulated crash cannot be swallowed.
- Authority:
  - live_authorized is never persisted or restored (D-15);
  - limit changes, RESUME and resolve are HUMAN only;
  - nothing on an AI path sets safety_exit, resumes, clears an NTC or touches LIVE.
- Secrets: no secret in logs, argv, env, DB rows, events, audit payloads, request_hash, ReconReport, ExecutionReport or the AI envelope. request_hash excludes timestamp, recvWindow and signature.
- Tests:
  - Linux-native;
  - exactly THREE property files in the whole phase, each holding property tests only, each about 3 s or less at the dev profile, with no @settings(max_examples):
    - tests/unit/execution/test_oms_properties.py
    - tests/unit/execution/test_dispatch_properties.py
    - tests/unit/recon/test_reconcile_properties.py
  - a stateful machine sets only stateful_step_count (minimum 15), built at module import;
  - oracles use Fraction and plain dicts, never product helpers;
  - expected outcomes come from the documentation (BX ids, RC and EX tables), never from the code under test;
  - fixtures are trimmed captured public data with a README line naming the .cache source; tests never read .cache.
- Handoff: honest counts; one line per mutation (the edit and the killing test id); complete=false with not_done when anything is left.

Mutation procedure (as in Phase 4):
- The host driver .cache/p5-impl/mutate.py:
  1. backs up the file;
  2. replaces the exact text;
  3. runs `linux_gate.py pytest --leg B -- <named ids>`;
  4. restores the file and checks its hash.
- At start it restores any file left mutated by a power cut.
- A surviving mutation means the tests are weak: fix the tests, not the list.

Allowed edits to Phase 1-4 files (exhaustive; everything else is unchanged):
- outcomes.py: append NOT_SENT; add classify_write_outcome and its tables. classify_read_outcome is unchanged.
- transport model.py: append HttpMethod members; add the two TransportSettings fields with empty defaults; add the write path in the two implementations and in signing.py.
- stream_seam.py: append StreamAccess.PRIVATE and StreamRoute.PRIVATE.
- market_client.py: ONE additive public read, fetch_mark_price_klines (GET /fapi/v1/markPriceKlines and the dapi twin), for the PaperVenue gap catch-up.
- Phase 4: append codes to risk_codes.py; the memory sinks stay for EPHEMERAL accounts.
- config: deferred.py rows removed as they are registered; keys.py appended; defaults.export.toml regenerated.
- The scope tables, test_tripwires.py, contracts.py and pyproject import-linter contracts: append rows and contracts; close the NOT_YET_ENFORCED rows that Phase 5 owns.
- The L8 core.sock verb pin and the H1/H2 mutation rows: re-pinned to the exact Phase 5 list.
- trader.adapters.paper docstring (C-07).
- docs:
  - one-line appends to GLOSSARY 2.12 (new codes) and 2.14 (key rows);
  - ARCHITECTURE AR-DB-03 rows for new tables and for the file paper.db (rule 1: a table is registered first);
  - AR-P-05 is NOT edited.
- trader_dash (E17): STOP LIVE and the emergency buttons enabled; the account cards read account.subscribe; the GO LIVE button calls live.go and shows its LIVE_LOCKED answer.

Must not change in the whole phase:
- BinanceAdapter, ExchangeAdapter, READ_METHODS, AdapterCapabilities.access, ReadOnlyAdapterView, MarketHub and its defaults.
- RiskEngine.evaluate behaviour, the RiskLimitSet fields and hash, and risk.limits.*.
- Rung and posture.py. Phase 5 code never reads Rung or CODE_CONSTANTS.margin_type / ceiling_at_start (static rule). Retiring the void constants is a later clean-up.
- universe.eligible.*, sec.gov.* and FORBIDDEN_NAME_RE.
- Phase 1-4 tests, except the exact tripwire, verb-pin and NOT_YET_ENFORCED lines named in the tasks.

========================================================================
4. THE FIRST WRITE PATH: EXACT GUARD AND TRIPWIRE CHANGES
========================================================================

4.1 Static guards

(a) tests/architecture/rules/scope.py
- PHASE_5_PACKAGES = frozenset({"trader.execution", "trader.recon", "trader.bus", "trader.adapters.sim", "trader.adapters.paper", "trader.admin.api", "trader.admin.audit", "trader.sys.control"}).
- _PHASE_5 = "ARCHITECTURE AR-P-05".
- PHASE_5_GRANTS: tuple[Grant, ...] starts empty. Each task appends the exact findings its own files produce, with the detail text taken from the scanner. Every row cites _PHASE_5 plus the owning ids and a reason.
- Rows by rule, and nothing else:
  - SCOPE-LATER: exactly these classes, each in its named file: ExecEngine (execution/engine.py), OMS (execution/oms.py), Guard (execution/guard.py), EmergencyJournal (execution/ejournal.py), Recon (recon/recon.py), SimExchange (adapters/sim/exchange.py), Bus (bus/outbox.py), Timers (bus/timers.py), AdminApi (admin/api/api.py), Audit (admin/audit/audit.py).
  - SCOPE-TRADE:
    - "defines" rows for submit_order, submit_algo, cancel_order, cancel_algo, amend_order, set_leverage and set_margin_type, ONLY in trader_domain/venue_ports.py, adapters/binance/trade_face.py, adapters/sim/exchange.py, adapters/paper/venue.py and trader_domain/venue_core.py;
    - "calls" rows for the same names ONLY in trader/execution/dispatch.py;
    - close_all: "defines" in execution/emergency.py; "calls" in admin/api/api.py and sys/control/emergency_mode.py.
  - SCOPE-STREAM:
    - the write-path literals in adapters/binance/trade_endpoints.py;
    - the identifiers POST, PUT and DELETE in transport model.py, httpx2_transport.py, stdlib_transport.py and signing.py (if the scanner finds them there);
    - "/private" in trader_domain/stream_seam.py;
    - the listenKey literals and identifiers in adapters/binance/user_stream.py;
    - the algoOrder literals in trade_endpoints.py and recon_reads.py.
  - SCOPE-URL (only if the service cannot reuse the existing composition-root constants): one row per production host in trader/sys/service/trade_wiring.py. The hosts are the four already in ctl real wiring.
  - No SCOPE-CRED, SCOPE-PROC or SCOPE-NET rows, except E18's exact SCOPE-NET row for the tool.sock server, if the L8 server module is not reused.
- _STREAM_WRITE_NAME already catches cancelAllOpenOrders, allOpenOrders, countdownCancelAll, newOrder and batchOrders. These get NO grant, ever.

(b) tests/architecture/test_tripwires.py
- CODE_PACKAGES |= PHASE_5_PACKAGES; ALL_GRANTS += PHASE_5_GRANTS.
- The zero-findings test for SCOPE-STREAM becomes: the raw SCOPE-STREAM findings over src EQUAL the set of PHASE_5_GRANTS SCOPE-STREAM rows (path, detail). A new write literal anywhere else is red, and a stale row is red.
- The identity guard becomes new_restricted_grants(<all earlier tables: PHASE_2 + PHASE_3 + LINUX_PORT + RUNTIME + EARLY_PORTAL + PHASE_4>, PHASE_5_GRANTS) == PINNED_PHASE_5_RESTRICTED. That is a list of (file name, rule, detail) triples written out in the test, so an appended row needs a visible test edit.
- "Nothing that trades" is extended with the exact Phase 5 (file, detail) set.
- New tests:
  - every Phase 5 grant names an existing file and "AR-P-05";
  - PHASE_5_PACKAGES is disjoint from earlier phases' sets;
  - every Phase 5 package docstring names Phase 5;
  - a pin of the SCOPE-LATER rows (the ten classes above; PaperBroker is not among them).

(c) Import-linter contracts (pyproject.toml, each with a ContractSpec and a breaking fixture in contracts.py)
- AR-P-05-DISPATCH (EX-T06 / RC-14):
  - source_modules: trader.execution.dispatch, trader.execution.emergency, trader.execution.ejournal, trader.execution.volatile, trader.sys.control.emergency_mode;
  - forbidden: trader.store, trader.execution.oms, trader.bus, trader.recon, trader.risk, trader.agent, trader.tools, trader.learn, trader.admin.api, trader_dash, trader_ctl, trader_harness, trader_shim, trader_lab;
  - allow_indirect_imports = false.
- AR-P-05-GUARD: trader.execution.guard and trader.recon may not import trader.risk. This closes the P4 R0 row.
- AR-P-05-TRADEFACE: every core package except trader.sys.service may not import trader.adapters.binance.trade_face, .trade_endpoints, .user_stream, .recon_reads or .license. This covers ctl, preflight, marketcheck, marketdata, risk, the engines and paper.
- AR-P-05-VENUES: trader.adapters.sim and trader.adapters.paper may not import trader.adapters.binance, sqlite3, sqlalchemy or alembic. paper.db is reached through a repository injected from trader.store.
- AR-P-05-INV03: trader.tools, trader.agent, trader.learn, trader_dash, trader_ctl, trader_harness and trader_shim may not import trader.execution or trader.adapters.binance.trade_face.
- Unchanged: AR-R-01-ENG, AR-D-06-SEAM, AR-D-06-WS, AR-B-01-NOCRED and AR-B-01-VAULT.
- NOT_YET_ENFORCED rows closed by Phase 5:
  - listenKey allow-list: E9;
  - EX-T06/RC-14: E0 contract, proven in E11;
  - AR-R-01-ENG scope: answered by the L0 ports in E1;
  - AR-R-01-IND scope: admin_wire in L0, E17;
  - AR-B-03/04 ADMIN half: E17. The TOOL half stays with Phase 6, or with E18 for tool.sock only.

(d) New AST and static tests (tests/architecture/test_exec_static.py and tests/security/)
- Only trader/execution/dispatch.py calls a VenueWrites method.
- BinanceTradeFace, BinanceReconReads and BinanceUserStream are constructed only in trader/sys/service.
- DispatchToken is constructed in exactly one module (execution/dispatch.py).
- LiveLockOpen is minted only in adapters/binance/license.py, only from phase_gate.live_lock_open(passed, keys.phase.live_requires).
- LiveAuthorization is constructed and live_authorized set true only in sys/control/authority.py. No migration column, key or file is named live_authorized. AuthorityState takes no Store argument.
- The phase's static rules: the BaseException ban; no time.sleep/time.time/datetime.now; no random/uuid/os.urandom; no Rung import; no CODE_CONSTANTS.margin_type; no "bench".
- tests/security/test_write_path_confinement.py: WRITE_TABLE equals EXACTLY the table in 4.4. The refused-by-name list is absent from every src string.
- tests/security/test_no_withdraw_path.py: zero /sapi, transfer or withdraw paths in src strings, and zero such requests in every campaign request log.

4.2 Runtime guards
- Transport write allow-list:
  - a non-GET request whose (method, origin, path) is not in write_targets (or, for listenKey, in stream_session_targets) raises RequestRefusedError BEFORE any I/O;
  - the default settings have both sets empty;
  - writes never reuse a kept-alive connection (protocol.py forbids HttpSession reuse for state-changing calls), so a CONNECT fault means NOT_SENT.
- Production write targets:
  - the service composition builds non-loopback write_targets only with a LiveLockOpen value;
  - before Phase 19 the production trade face exists with write_targets = {} and every write call answers NOT_SENT ("LIVE_LOCKED") before I/O;
  - the listenKey POST/PUT targets (stream_session_targets) are built with the user's U1 yes and need no LiveLockOpen: they carry no trading effect, and the live account display needs them (row 135).
- LiveGate (sys/control/live_gate.py): a LIVE risk-increasing dispatch needs ALL of:
  - (1) live_lock_open(passed, 19);
  - (2) a LiveAuthorization of this boot binding the package hash, the LIVE_CONFIRMED limit-set hash, the account fingerprint and the key fingerprint;
  - (3) the current limit set tighter_or_equal to the confirmed one (P4);
  - (4) no STOP LIVE and no EMERGENCY;
  - (5) no NTC.WITHDRAWAL_PERMISSION_DETECTED;
  - (6) the entry gate open;
  - (7) for MANUAL origin, the user's own paired-device request.
  Otherwise the intent is REJECTED with NTC.LIVE_NOT_AUTHORIZED (or the specific code), never re-routed to another book.
- DispatchToken: every VenueWrites method takes it as its first argument. Only ExecEngine.dispatch makes one, after tx2 is durable.
- core.sock peers: SO_PEERCRED allow-list per verb (4.3). trader uid 1000 is never allowed. tool.sock (E18) allows uid 1000 only and offers only intent.submit for the PAPER and SIMULATION books.

4.3 core.sock verbs (schemas in trader_domain/admin_wire.py; re-pins the L8 list)

| Verb | Kind | Peers | Confirmation | Effect |
|---|---|---|---|---|
| health, market.snapshot, market.subscribe | read (L8) | 0, 1002, 1003 | none | unchanged |
| account.snapshot, account.subscribe | read | 0, 1002 | none | reconciled balances, positions, open orders; pushed from the user-data stream (row 135) |
| orders.list, fills.list, protection.status, recon.report, journal.tail, live.status, risk.status | read | 0, 1002 | none | ExecutionReport/ReconReport shapes; P4 Portfolio.metrics (H5-12) |
| live.stop | risk-reducing | 0, 1002 (paired device), 1003 | one click | live_authorized=false; ENTRY_GATE_CANCEL on the LIVE book; protection stays |
| emergency.stop | risk-reducing | 0, 1002, 1003 | one confirmation | M§54 Emergency Stop (section 7.7) |
| emergency.close_all | risk-reducing | 0, 1002 | one confirmation | M§54 Close All |
| emergency.cancel_entries | risk-reducing | 0, 1002 | one confirmation | M§54 Cancel Orders: own entry types, by id |
| live.go | authority | 0, 1002 | the 8 M§77 items and the typed phrase "LIVE TRADING CONFIRMATION" | audit first; LIVE_LOCKED while phase_gate rows 1..19 are missing |
| risk.resume | authority | 0, 1002 | typed reason | P4 resume (HUMAN; refused while the condition holds) |
| limits.set | authority | 0, 1002 | typed confirmation | P4 H5-10 (HUMAN only, audited before effect, voids a LiveAuthorization if looser) |
| recon.resolve | authority | 0, 1002 | typed reason | clears a HALTED or a WITHDRAWAL NTC only after the condition is gone |

- No verb exists for:
  - margin type, leverage, position or asset mode;
  - transfers, credentials or configuration other than limits;
  - resuming after STOP LIVE other than live.go;
  - any AI path.
- The deploy uid's activation stays refused while live_authorized (L10).

4.4 WRITE_TABLE (adapters/binance/trade_endpoints.py), exact

- USD-M:
  - POST /fapi/v1/order (LIMIT, MARKET; ORDER count 1, IP 0);
  - DELETE /fapi/v1/order (by origClientOrderId);
  - PUT /fapi/v1/order (amend, LIMIT only, with modifyId);
  - POST /fapi/v1/algoOrder (algoType CONDITIONAL);
  - DELETE /fapi/v1/algoOrder (by clientAlgoId);
  - POST /fapi/v1/leverage;
  - POST /fapi/v1/marginType.
- COIN-M:
  - POST, DELETE and PUT /dapi/v1/order (PUT needs price and quantity, DOC CM-UM C.2);
  - POST and DELETE /dapi/v1/algoOrder (DOC CM-UM C.5; parameters UNVERIFIED);
  - POST /dapi/v1/leverage;
  - POST /dapi/v1/marginType.
- Stream session class: POST and PUT /fapi/v1/listenKey and /dapi/v1/listenKey.
- Refused by name (never in any table): batchOrders (POST, PUT, DELETE), allOpenOrders, algoOpenOrders, countdownCancelAll, positionSide/dual POST, multiAssetsMargin POST, positionMargin, listenKey DELETE, /fapi/v1/order/test, any /sapi path, transfer, withdraw.

4.5 New signed reads (BinanceReconReads; each needs U1; weights DOC)

USD-M:
- GET /fapi/v1/order by origClientOrderId (1);
- GET /fapi/v1/algoOrder by clientAlgoId (1);
- GET /fapi/v1/openOrders (1 with symbol, 40 without);
- GET /fapi/v1/openAlgoOrders (1 with symbol, 40 without);
- GET /fapi/v1/allOrders (5; window under 7 days; limit 1000);
- GET /fapi/v1/allAlgoOrders (5; symbol required);
- GET /fapi/v1/userTrades (5; 7-day span; 3 months back);
- GET /fapi/v1/forceOrders (20 with symbol, 50 without);
- GET /fapi/v1/income (30; startTime/endTime windows, no page from 2026-10-16);
- GET /fapi/v1/symbolConfig (5);
- GET /fapi/v1/accountConfig (5);
- GET /fapi/v1/positionSide/dual (30);
- GET /fapi/v1/multiAssetsMargin (30);
- GET /fapi/v1/apiTradingStatus (1 with symbol, 10 without);
- GET /fapi/v1/leverageBracket (1);
- GET /fapi/v1/commissionRate (20);
- GET /fapi/v1/orderAmendment (1);
- GET /fapi/v3/positionRisk (5), /fapi/v3/balance (5) and /fapi/v3/account (5).

COIN-M twins:
- order, openOrders, openAlgoOrders, allOrders (limit 100), userTrades, forceOrders, income, positionRisk, balance, account;
- leverageBracket on /dapi/v2;
- commissionRate.

Spot host: GET /sapi/v1/account/apiRestrictions (1). Phase 2 already reads it; polled every 900 s and before GO LIVE.

========================================================================
5. STATE MACHINES (L0 exec_machine.py; only OMS writes them)
========================================================================

Evidence sources:
- R = REST reply to our own call;
- S = user-data event (ORDER_TRADE_UPDATE, ALGO_UPDATE; TRADE_LITE is a wake-up hint only);
- Q = a query or reconciliation read;
- L = local (validation, journal);
- T = timer.

Precedence on conflict: Q beats R beats S (INV-09). A REST read whose updateTime >= T supersedes stream events with T <= updateTime, comparing exchange times only. cum_qty (z) never decreases, and a terminal state never regresses. S advances the state at once but is provisional until a verification read inside exec.settle_window_ms.

5.1 Normal order (kind ORDER)

| # | From | Evidence | Condition | To | Effects |
|---|---|---|---|---|---|
| O1 | start | L | tx1 committed (intent CAS APPROVED to DISPATCHED, dispatch row, order row, audit, outbox, P4 mark_dispatched) | CREATED | the symbol lock is held |
| O2 | CREATED | L | local validation, recheck, LiveGate or sink failure; or restart finds no tx2 | REJECTED (outcome NOT_SENT) | intent FAILED or a new attempt per N2/N3; reservation released |
| O3 | CREATED | L | tx2 committed (SENT, sign_ts_ms, horizon_local_ns) | SENT | the bytes may now leave |
| O4 | SENT | R 200 status NEW / S x=NEW / Q status NEW | none | ACKED | none |
| O5 | SENT, ACKED | R RESULT executedQty>0 / S x=TRADE / Q executedQty>0 | partial | PARTIALLY_FILLED | fill rows; apply_fill; protection placed at once (sized to the confirmed fill) |
| O6 | SENT, ACKED, PARTIALLY_FILLED | as O5 | executedQty = origQty | FILLED | as O5 |
| O7 | SENT, ACKED, PARTIALLY_FILLED | R RESULT EXPIRED / S X=EXPIRED or EXPIRED_IN_MATCH (er kept) / Q | none | EXPIRED | terminal partial if cum_qty > 0; release the unfilled reservation |
| O8 | SENT | R outcome REJECTED, RETRYABLE_FAILURE or AUTH_OR_CLOCK | none | REJECTED | release the reservation; EXCH.* code to the caller; -1021 triggers a clock round |
| O9 | SENT | R INDETERMINATE (503 "Unknown error", -1006, -1007, -5028, 408, other 5XX, unparsable) / transport fault WRITE or READ / R STATE_CONFLICT -4116 / restart without terminal evidence | none | UNKNOWN | symbol FROZEN for entries; reservation kept whole; L-B loop |
| O10 | ACKED, PARTIALLY_FILLED | L | own cancel journaled and sent (CANCEL_ENTRY or CLEANUP) | same state, pending_op=CANCEL | none |
| O11 | pending_op=CANCEL | R 200 CANCELED (executedQty kept) / S X=CANCELED / Q | none | CANCELED | release the unfilled part |
| O12 | pending_op=CANCEL | S/Q fill | the fill won the race | FILLED or PARTIALLY_FILLED | the fill is protected first |
| O13 | pending_op=CANCEL | R -2011 or -2013, or a timeout | none | unchanged | GET by origClientOrderId decides; nothing is inferred |
| O14 | ACKED, PARTIALLY_FILLED | S X=EXPIRED er 1/3 (STP), 4 (reduce-only knock-out), 5 (liquidation), 6 (GTE), 7 (delisted), or GTD end | none | EXPIRED | er kept; er 5 feeds recon section 7 |
| O15 | any non-terminal | S/Q | unknown enum value, or a contradiction older than the settle window | UNKNOWN | as O9 |
| O16 | UNKNOWN | S with the cid / Q found by origClientOrderId | none | the exchange's state | adopt; protect if filled; unfreeze after 2 stable reads |
| O17 | UNKNOWN | Q | ALL of: now >= max(horizon, sent + settle window); 2 reads of GET by cid answer -2013 at least 1 s apart; openOrders(symbol) has no cid; allOrders since sent has no cid; userTrades from the cursor has no orderId match; positionRisk is unchanged since the pre-dispatch read | ABSENT | intent FAILED; an entry type starts the quarantine (keeps freeze and reservation) |
| O18 | ABSENT | S/Q | an order or fill carrying the cid appears | the exchange's state | the only legal exit from a terminal state ("late order", RC-Q04); adopt, protect, incident; N12 if it is excess |
| O19 | any terminal | S/Q | contradicting evidence | unchanged | mismatch incident, logged |

Terminal states: FILLED, CANCELED, EXPIRED, REJECTED, ABSENT.

5.2 Algo (conditional) order (kind ALGO; DOC: algoStatus NEW, CANCELED, TRIGGERING, TRIGGERED, FINISHED, REJECTED, EXPIRED)

| # | From | Evidence | Condition | To | Effects |
|---|---|---|---|---|---|
| A1 | CREATED to SENT | L | as O1-O3 | SENT | none |
| A2 | SENT | R 200 algoStatus NEW / S ALGO_UPDATE X=NEW / Q | none | ACKED | the protection check starts (deadline) |
| A3 | ACKED | S X=TRIGGERING or TRIGGERED (ai = engine orderId) / Q actualOrderId set | none | TRIGGERED | follow the engine order by actualOrderId |
| A4 | TRIGGERED | Q/S on the engine order | FILLED, CANCELED or EXPIRED | the same | FINISHED alone is never a result |
| A5 | ACKED, TRIGGERED | S X=REJECTED (rm = reason) | none | REJECTED | PROTECTION_MISSING; Guard emergency reduce-only MARKET |
| A6 | ACKED | S X=EXPIRED | position flat | EXPIRED | normal (GTE after flat) |
| A7 | ACKED | S X=EXPIRED | position open | EXPIRED | PROTECTION_MISSING; re-place within the deadline, else emergency close |
| A8 | ACKED | L/R/S/Q | cancel journaled, then R/S/Q CANCELED | CANCELED | -4117 means read again after 500 ms, never resend |
| A9 | SENT | R -2021 or -4142 (would trigger at once) | none | REJECTED | the mark has passed the stop: immediate emergency reduce-only close |
| A10 | SENT | R -4137 or -4138 | WHOLE_POSITION cover | REJECTED | fall back to QUANTITY cover inside the deadline; persist the capability |
| A11 | SENT | R -4045 / -4120 | none | REJECTED | -4120 counts as an engine fault (wrong route = our bug) |
| A12 | SENT | as O9 | none | UNKNOWN | USD-M: GET algoOrder by clientAlgoId. COIN-M: openAlgoOrders(symbol) + positionRisk + allOrders. N5: place again after the deadline rather than wait |
| A13 | ACKED, TRIGGERED | Q | stalled TRIGGERING longer than protect.trigger_stall_ms | unchanged | emergency reduce-only close |

- Untriggered algo orders cannot be modified (DOC). A stop moves by place-new, verify, cancel-old.
- If two stops cannot coexist (UNVERIFIED BX-PROBE-06), the move is cancel, place, verify, with the gap bounded by protect.replace.max_gap_ms.

5.3 Amend (LIMIT only; PUT order with a persistent modifyId counter)
- -5027 "no need" counts as success.
- -5043 (a pending modification): read again.
- -5026 (limit exceeded): cancel, then a new attempt (role rpl) after RiskGate.recheck.
- Timeout: read the order and GET orderAmendment for the modifyId.
- A quantity at or below executedQty cancels the order (DOC). A GTX amend that would cross cancels it (DOC).
- Amend resets STP to NONE (DOC STP FAQ), so a protective or reduce-only order is never amended; it is replaced.

5.4 Intent (P4 states, then Phase 5)

| From | Condition | To |
|---|---|---|
| RECEIVED | Phase 4 | APPROVED or REJECTED |
| APPROVED | not dispatched within exec.intent.ttl_s (60) | EXPIRED (reservation released) |
| APPROVED | dispatch recheck fails (verdict older than exec.risk.max_verdict_age_ms, or the limit hash, kill state, position or symbol state changed) | REJECTED |
| APPROVED | tx1 | DISPATCHED |
| DISPATCHED | primary order terminal and every fill protected and VERIFIED | COMPLETED |
| DISPATCHED | primary REJECTED, NOT_SENT or ABSENT with zero fill | FAILED |
| DISPATCHED | primary UNKNOWN | stays DISPATCHED (symbol frozen, reservation whole) |

An identical resubmission returns the stored intent (RISK.DUPLICATE_INTENT).

5.5 Trade (GL 2.11, unchanged)
- States: PENDING_ENTRY, OPENING, OPEN_PROTECTED, OPEN_UNPROTECTED (alarm with deadline), ADJUSTING, CLOSING, CLOSED, UNKNOWN.
- OPEN_UNPROTECTED is left ONLY by verified protection or a reduce-only close (property OP-1).
- Origin: AI, MANUAL or SYSTEM.
- Added exit reasons: LIQUIDATION, ADL, DELIVERY_SETTLEMENT, EXTERNAL_CLOSE, STOP_LOSS_HIT, TAKE_PROFIT_HIT, TRAILING_STOP_HIT, PROTECTION_UNVERIFIABLE, AI_OUTAGE_POLICY, ACCOUNT_BREACH, WIND_DOWN.
- Each trade stores:
  - the entry-to-stop window (first fill to protection VERIFIED);
  - slippage against the reference price;
  - the protection verification latency.

5.6 Write outcome classifier (outcomes.classify_write_outcome; table pinned by test_write_outcome.py with the DOC source of each row)
- A code outranks the HTTP status.
- ACCEPTED: HTTP 200 with no error code.
- NOT_SENT: a transport fault in phase CONNECT, or a local refusal (RequestRefusedError, LIVE_LOCKED, validation).
- REJECTED (definitive 4XX; no order exists):
  - the existing REJECTED_CODES and ranges;
  - plus, for writes, -4087, -4088, -4109, -4131, -4135, -4137, -4138, -4140, -4141, -4142, -4161, -4183, -4184, -4192, -4210, -4211, -4402, -4403, -5040, -5047 and -2023.
  - EXCH codes:
    - REJECTED_FILTER: -1111, -4003..-4005, -4014, -4023, -4131, -4164;
    - REJECTED_MARGIN: -2018, -2019;
    - REJECTED_REDUCE_ONLY: -2022, -4118;
    - SYMBOL_RESTRICTED: -4105..-4107, -4400, -4401, -4140, -4141;
    - ACCOUNT_RESTRICTED: -4087, -4088, -4109, -4189, -4192, -4402, -4403, -2023;
    - REJECTED_OTHER: the rest. -4120 also counts an engine fault.
- RETRYABLE_FAILURE (documented 100% failure): 503 "Service Unavailable."; -1008 (reduce-only, closePosition and cancels are exempt); -1001.
- RATE_LIMITED: 429, 418 (stop everything until the ban ends), -1003, -1015.
- AUTH_OR_CLOCK: -1021, -1022, -2014, -2015, -1002. -1021 triggers a clock round and never a loop.
- STATE_CONFLICT: -2011, -2013, -4116, -4117, -4046, -4059, -5026, -5027, -5043. Read the actual state. On a submit, the OMS maps it to UNKNOWN.
- INDETERMINATE:
  - 503 "Unknown error...", any other 503 text, 408, other 5XX;
  - -1006, -1007, -5028 (with clock resync), -1016;
  - a transport fault in phase WRITE or READ;
  - an unparsable body;
  - any unknown code.

========================================================================
6. IDENTIFIERS, IDEMPOTENCY AND THE ACCEPTANCE HORIZON
========================================================================

Identifiers:
- trade_intent_id: Phase 4 R2, "ti_" + 26 Crockford base32 characters of the SHA-256 of {v:1, strategy_version_id, book, symbol, action, trade_ref, target_ref, trigger_ref, leg}. The book is in the hash, so a LIVE intent and its PAPER twin get different ids.
- System intents (Guard, emergency, repairs) get deterministic ids from trigger_ref = job kind + outbox event id (EX-14, EX-70). A restart therefore cannot send a second close.
- DispatchKey = (intent_id, purpose, attempt, slice), UNIQUE in core.db.
- purpose is one of: PRIMARY, PROTECT_STOP, PROTECT_TP, PROTECT_TRAIL, AMEND, CANCEL_ENTRY, CLEANUP, SETTING_MARGIN, SETTING_LEVERAGE, EMERGENCY, OUTAGE_CLOSE, KILL_FLATTEN, LIQ_REDUCE, EXCESS_CLOSE.
- cid as in C-01. The book letter is L, P, S or B.
- Ownership regex: ^(ent|add|rpl|red|cls|stp|tkp|trl|emg|bkp|brc|lqr|xsc|kfl|man)[LPSB][0-9]{2}-[0-9A-HJKMNP-TV-Z]{26}$.
- Exchange-generated ids (DOC user-data pages):
  - "autoclose-" means liquidation;
  - "adl_autoclose" means ADL;
  - "settlement_autoclose-" means delivery or delist settlement (DOC only on a legacy Portfolio-Margin page, so UNVERIFIED for fapi/dapi). Fallback: symbol status DELIVERING/DELIVERED plus flat.
- Anything else is FOREIGN.
- Settings calls carry no client id. They use the dispatch key, a target-value check (-4046 and -4059 count as success only after the read-back) and GET symbolConfig.

Never-duplicate rules:
- N1: one dispatch key gives one cid (UNIQUE). One attempt in flight per (intent, purpose).
- N2: no resend, ever. A new attempt is attempt+1 with a new cid. It is allowed only when the previous attempt is terminal and either definitively rejected, or verified ABSENT after its acceptance horizon.
- N3: entries (ent, add, rpl, man) get NO automatic retry (exec.retry.entry_attempts = 0). A new entry is a new decision.
- N4: reduce-only and protective orders get at most exec.retry.reduce_only_attempts = 3, each after a by-id query, with backoff [200, 400, 800] ms.
- N5 (asymmetry, on purpose): a transient duplicate stop is harmless (reduce-only or closePosition; RC-P07 keeps one and cancels the rest by id), but a missing stop is not. So protection re-places after the deadline rather than waiting for certainty. Entries are the opposite.
- N6: a symbol with any UNKNOWN order is FROZEN for entries. Protection, reduce-only orders and cancels by id stay allowed.
- N7: at restart, every SENT row without terminal evidence becomes UNKNOWN and is resolved before any new intent on that symbol. Every CREATED row without tx2 becomes NOT_SENT.
- N8: an ABSENT entry (ent, add, rpl, man) starts the quarantine: the symbol stays frozen and the full reservation is held for recon.absent.quarantine_s = 60 plus 2 stable reads.
- N9: the same ti_ resubmitted returns the stored intent (RISK.DUPLICATE_INTENT).
- N10: the quantity sent over all attempts and slices is at most approved minus confirmed_filled (EX-12).
- N11: foreign orders and positions are never cancelled, closed or protected.
- N12: excess exposure for one ti_ (two working orders, or a late fill of an ABSENT order) is an INV-07 breach. Response:
  - cancel the extra order by id;
  - reduce-only close of exactly the excess (role xsc);
  - freeze the symbol;
  - an EXCHANGE_FAULT input.
- N13: after a lost commit (durability sentinel, 7.5 D14), Recon recomputes the candidate cids of every surviving intent for attempts 0..exec.retry.reduce_only_attempts and queries each by id before any dispatch on that symbol.

Clock and acceptance horizon:
- DOC acceptance rule: timestamp < serverTime + 1000 and serverTime - timestamp <= recvWindow.
- Signing already uses corrected time minus uncertainty (clock.py signing_timestamp_ms), so a timestamp is never ahead of the exchange.
- horizon_local = sign_local + exec.recv_window_write_ms + uncertainty_at_sign + exec.acceptance_margin_ms (1000). It is stored on the dispatch row. ABSENT is never decided before the horizon (test T3).
- The REST query lag after an accept has no documented bound. So the entry quarantine stays, and the residual is tested as an example (RC-FT30 with a 90 s lag), never as a property.
- Rule K1, the boot clock gate (L9): no signed request until wall time >= the persisted mark, realtime minus monotonic is stable for 30 s, and a ClockOffsetEstimator round is USABLE.
- Rule K3:
  - |offset| + uncertainty > time.offset_alarm_ms gives NTC.CLOCK_SKEW: entries blocked, reads and protective writes continue;
  - a wall-clock step invalidates the samples and starts a new round;
  - the journal is ordered by sequence and monotonic time, never by host wall time;
  - the UTC day comes from the exchange-corrected clock.

========================================================================
7. RECONCILIATION RULES (Recon judges and never submits; repairs are system intents dispatched by ExecEngine)
========================================================================

7.1 Authoritative reads per venue (push events are hints): section 4.5.
- GET order is not found for CANCELED/EXPIRED orders with no fill older than 3 days, or for any order older than 90 days (DOC).
- Since 2026-08-05 forceOrders, allOrders and userTrades may return both UM and CM data (DOC; exact semantics UNVERIFIED). Both venues are always read and deduplicated by (venue, symbol, id).

7.2 Loops and triggers

| Loop | Trigger | Action |
|---|---|---|
| L-A | after every state-changing action | QUICK: GET by id plus the symbol's three-way join, before the ExecutionReport is built |
| L-B | INDETERMINATE | QUICK every exec.indeterminate.recheck_ms (1000) until resolved; at recon.max_resolve_s (120) the venue goes HALTED (entries blocked, protection continues) |
| L-C | start, crash | FULL recovery sequence (7.6) |
| L-D | periodic light polls | positions 30 s, working orders 30 s, algo orders 30 s (COIN-M 10 s), balance 60 s, symbolConfig 600 s, mode flags 900 s, apiTradingStatus 300 s, permissions 900 s |
| L-E | periodic FULL | every recon.periodic_full_s (900): adds userTrades, income, allOrders and forceOrders deltas |
| L-F | stream gap (disconnect, silence beyond stream.user.silence_s, 23 h rotation overlap, IP change after a PPPoE redial) | venue STALE (entries blocked), FULL run, resume after recon.stable_reads_required (2) and recon.net.recover_hold_s (30). The private stream is opened and BUFFERED before the REST reads (there is no sequence number, BX-STR-04) |
| L-G | listenKeyExpired, or PUT -1125 | POST a new key (returns the active key, DOC), reconnect, FULL. Keepalive PUT every stream.user.keepalive_s (1500). Never DELETE |
| L-H | MARGIN_CALL, ACCOUNT_CONFIG_UPDATE, or ACCOUNT_UPDATE m in {WITHDRAW, ADMIN_WITHDRAW, MARGIN_TYPE_CHANGE, ASSET_TRANSFER, DEPOSIT, AUTO_EXCHANGE, INSURANCE_CLEAR, ADJUSTMENT} | QUICK; FULL if unexplained |
| L-I | quarantine | RC-Q03 every recon.absent.recheck_s (10) |
| L-J | every FULL and every boot | durability sentinel (D14) |

7.3 Algorithm (RC section 3)
- Read set, then a per-object verdict:
  - MATCH;
  - DRIFT (inside tolerance: adopt and log);
  - PENDING (younger than the settle window);
  - MISMATCH;
  - UNKNOWN (a read failed: never "missing", never "flat").
- The OMS adopts the exchange. Repairs are system intents.
- A freeze is released after 2 agreeing reads.
- Protection join (RC 4.3): positionRisk(symbol) + openAlgoOrders(symbol) + openOrders(symbol). The checks:
  - opposite side;
  - covers abs(positionAmt);
  - trigger on the loss side of the mark and short of liquidationPrice;
  - working type as planned.
  If either open-order read fails, the verdict is UNKNOWN, never MISSING.

7.4 Evidence and quarantine
- ABSENT is evidence, not proof (O17).
- The entry quarantine Q01-Q06 is kept.
- A late order after release is adopted, protected and reported as an incident (N12 if it is excess).

7.5 Drift table (each row = adopt the exchange + the action; tolerances are proposed defaults)

| Id | Object | Tolerance | Action |
|---|---|---|---|
| D1 | order status / executedQty by cid | 0 steps | PENDING up to the settle window; then adopt and FREEZE the symbol until 2 stable reads; contradicting a terminal state is an incident |
| D2 | position quantity vs fill ledger | recon.tol.qty_steps = 0 | explained by userTrades: adopt, repair, re-verify protection. Unexplained or side flipped: FREEZE, NTC.UNKNOWN_POSITION_STATE, re-verify protection now (an old-side stop is wrong-side, RC-P04), EXCHANGE_FAULT input, HALTED at 120 s. More than approved for one ti_: N12 |
| D3 | foreign position or order | none | on a symbol we trade or hold: FREEZE that symbol, alert, never touched; Risk counts it through AccountReader. Elsewhere: record only |
| D4 | liquidationPrice vs the P4 estimate | recon.tol.liq_price_fraction = 0.005 | beyond tolerance and nearer than required: Guard LIQ_REDUCE (role lqr, reduce by protect.liq.reduce_fraction, never add margin); otherwise record |
| D5 | wallet balance per asset vs expected (last reconciled + realized PnL - commission + funding + explained flows) | max(recon.tol.balance_fraction 0.0005 x equity, recon.tol.balance_min_units 0.01) | explained by an ACCOUNT_UPDATE reason or income: adopt, flows go to the P4 day ledger. WITHDRAW / ADMIN_WITHDRAW: HALTED + NTC.WITHDRAWAL_PERMISSION_DETECTED + LiveAuthorization void. Unexplained: NTC.EXCHANGE_INCONSISTENT, HALTED after 120 s |
| D6 | leverage vs expected | exact | flat: re-set before the next entry. Position open: adopt for risk, block entries and ADD on the symbol, alert; never lower isolated leverage with a position open (-4161) |
| D7 | margin type vs expected | exact | flat: re-set before the next entry. Position open: adopt, block entries on the symbol, alert (-4048) |
| D8 | dualSidePosition or multiAssetsMargin true | none | RISK.ACCOUNT_MODE_UNSUPPORTED on both venues (P4 D-10); reductions allowed; never written (U10) |
| D9 | protection join MISSING / INVALID / WRONG_QUANTITY / LOST / DUPLICATE / ORPHAN (RC-P01..P07) | none | MISSING: protect first; unverifiable at the deadline: emergency close; DUPLICATE: keep one, cancel the rest by id |
| D10 | fills | exact by (venue, symbol, trade id) | missing: fetch via userTrades; duplicates ignored; stream commission is provisional, userTrades commission is final |
| D11 | funding vs rate x notional | 1e-6 relative | information; drift is an incident |
| D12 | apiTradingStatus isLocked or reduce-only indicators; -4105..-4107, -4400, -4401, positionControlSide other than NONE | none | NTC.SYMBOL_REDUCE_ONLY or NTC.EXCHANGE_DEGRADED; entries blocked, reductions continue |
| D13 | permissions vs baseline | none | withdrawals or transfers enabled: HALTED + LiveAuthorization void (EX-76); other drift: alert |
| D14 | our-prefix order with no journal row (lost commit or old backup) | none | entry types: cancel by id; protective: adopt; DURABILITY_VIOLATION + EXCHANGE_FAULT input; N13 |
| D15 | quarterly delivery | none | classified DELIVERY_SETTLEMENT (prefix, else contract status plus flat), no alarm; open orders on a delivered symbol are read and adopted or found absent (whether delivery cancels them is UNVERIFIED) |
| D16 | TradFi closed session | none | silence and a frozen index are not faults; stops rest; entries are blocked by P4 D-17 |

Every row is a pure decision in recon_model.py. No drift row ever flattens a book (only P4 DRAWDOWN with FLATTEN does).

7.6 Start recovery sequence (M§65, adapted to the router)
1. S0 (supervisor): clock gate; vault state.
2. S1: process guard; bootstrap; Store single writer; PRAGMA quick_check; migrations. On failure: HALTED start using the emergency configuration plus the exchange listing only (RC-15, RC-FT26).
3. S2: a ClockOffsetEstimator round (8 probes). |offset| + uncertainty <= 500 ms, else NTC.CLOCK_SKEW.
4. S3: journal scan:
   - CREATED without tx2 becomes NOT_SENT;
   - SENT becomes UNKNOWN;
   - reload the jobs and quarantines;
   - merge any pending EmergencyJournal file (EJ_REPLAY, idempotent).
5. S4: open both private streams and BUFFER; the Phase 3 hub is ready.
6. S5: FULL REST per venue:
   - modes and apiTradingStatus;
   - balances and positions;
   - unfiltered openOrders and openAlgoOrders (40 each, startup only);
   - userTrades from the cursors;
   - allOrders, allAlgoOrders, forceOrders and income since the last heartbeat.
7. S6: resolve every UNKNOWN by id; classify closures in the gap; adopt orphans; durability sentinel and N13.
8. S7: PROTECT FIRST. Three-way join per position, then place, verify or emergency-close, before any other dispatch (checked on the request log).
9. S8: ENTRY_GATE_CANCEL of our working entries on the LIVE book (RC-09, BK-07), after their fills are protected.
10. S9: restore the Phase 4 RiskState per book from the chained records and reconciled state. A durable book stays UNRESTORED (RISK.STATE_NOT_RESTORED) until this step. Day-start equity is rebuilt from income by time windows if the outage crossed 00:00 UTC (H5-08, D-24).
11. S10: apply buffered events with T > read time; 2 stable reads; an outbox notice to the portal.
12. S11: RUNNING, DEGRADED or HALTED.
    - live_authorized = false (D-15). LIVE risk-increasing intents wait for GO LIVE.
    - Protection and reduce-only management continue.
    - The PAPER and SIMULATION books resume by themselves.

Internet loss (M§66):
- NTC.NETWORK_DOWN; in-flight writes become INDETERMINATE;
- probes with backoff 1-30 s and jitter, no storm;
- on 429: non-essential lanes stop; on 418: nothing is sent until the ban ends;
- reconnect the streams; FULL over the outage window; verify protection; hold recon.net.recover_hold_s; resume.

7.7 M§54 procedures (each idempotent, restartable, journaled step by step before it acts; safety exits fall back to the EmergencyJournal)
- Emergency Stop:
  1. live_authorized=false; USER_STOP trip (P4);
  2. list both stores and cancel our entry-type orders by id;
  3. keep verified protection;
  4. reduce-only MARKET close of any position whose protection is unverified.
- Close All:
  1. cancel entries;
  2. reduce-only MARKET for abs(positionAmt) per symbol, largest notional first (role kfl);
  3. two flat reads;
  4. cancel leftover protection by id.
- Cancel Orders: our entry types by id only. Never allOpenOrders, never a foreign order.
- Disable New Orders = STOP LIVE.
- Provider, Exchange, Network, Data and AI failure modes block entries. Reductions, cancels and protection are still attempted. With no AI, Guard acts alone and HOLD_PROTECTED applies (RD-Q-14).
- KillCommand (P4): CANCEL_ENTRIES, plus FLATTEN when DRAWDOWN with drawdown_breach_action = FLATTEN. Phase 5 never flattens a book on its own.

7.8 Mapping onto Phase 4 (no new authority)
- OperatingFacts fed by Phase 5:
  - reconciliation (PENDING, FAILED);
  - exchange_degraded, network_down, clock_usable, db_ok, audit_ok;
  - withdrawal_permission_detected;
  - unknown_position_symbols.
- Auto-clearing gates: NTC.RECONCILIATION_PENDING (S or G), EXCHANGE_DEGRADED, NETWORK_DOWN, CLOCK_SKEW, SYMBOL_FROZEN, UNKNOWN_POSITION_STATE, SYMBOL_REDUCE_ONLY. They block risk-increasing intents only.
- EXCHANGE_FAULT trip inputs:
  - (a) any HALTED episode;
  - (b) an unexplained position mismatch (D2);
  - (c) an INV-07 breach (N12);
  - (d) DURABILITY_VIOLATION (D14);
  - (e) a LIQUIDATION of our position (U7);
  - (f) at least exec.fault.unknown_trip_count (3) UNKNOWN outcomes resolved ABSENT or late within exec.fault.unknown_trip_window_s (3600).

========================================================================
8. THE PAPER VENUE (PaperVenue v1; same ports as LIVE; LIVE differs only by the venue instance, the signer and LiveGate)
========================================================================

Structure:
- One pure VenueCore (trader_domain/venue_core.py): matching, margin, liquidation approximation, funding; Decimal; injected clock.
- PaperVenue = VenueCore + live Phase 3 hub data (local depth book, bookTicker, markPrice@1s, closed 1m klines, tradingSchedule) + the exchange-corrected clock + paper.db (synchronous=FULL, through a trader.store repository) + a "wire" layer (latency, optional faults).
- SimExchange = VenueCore + scripted or recorded data + a virtual clock + the RC 9.1 fault catalogue.
- PaperVenue needs NO exchange key. It runs while the vault is KEY_MISSING.
- It sends zero non-GET requests (proven by the transport spy).

Fill model v1 (every record carries fill_model_version and the label UNCALIBRATED; Phase 13 calibrates):
- Latency: submit-to-match delay sampled from the hub's measured REST round trips per host (RestRttWindow, fapi and dapi separately); ack at one round trip, events at half.
- MARKET (capped IOC per section 9 E14):
  - walk the book at t + latency;
  - reject when the best price breaks PERCENT_PRICE (-4131 equivalent);
  - fill levels within mark x (1 +/- marketTakeBound);
  - the remainder EXPIRES with er = 9.
- LIMIT IOC/FOK: walk to the limit. FOK is all or nothing (-5021). A GTX that would cross is rejected (-5022).
- Resting LIMIT (GTD/GTC/GTX): conservative trade-through rule.
  - A buy fills only after the best ask is strictly below the limit (no fill on touch: there is no queue data and no trade tape, because aggTrade is not subscribed, market_ports.py:311).
  - Fill at the limit price, at most the opposite quantity at that level per book update; maker fee.
  - GTD auto-cancel at goodTillDate.
- Stops: trigger on the MARK_PRICE stream (1 s), then a reduce-only MARKET walk after latency. closePosition closes the whole position. A gap fills at the walked price, never at the trigger.
- Liquidation: isolated liquidation price from the P4 SYNTHETIC_PAPER brackets (labelled an approximation). On a mark cross, close at that price with exchangeInfo liquidationFee (LIVE 0.0125 crypto, 0.015 TSLA), and emit c = "autoclose-PAPER...", X = NEW.
- Funding: at the funding time, -position notional x rate, as ACCOUNT_UPDATE m = FUNDING_FEE.
- Fees: P4 paper.fee.taker_rate 0.0005 and maker 0.0002 (labelled). The commission asset is per venue (the coin on COIN-M).
- COIN-M: integer contracts (contractSize 100 BTCUSD, LIVE); contract-weighted harmonic VWAP (P4 combined_entry); PnL in the coin.
- ADL: not modelled in PAPER (documented); injected in SIM.
- Faults: paper.fault.rate = 0.002 of lost replies after accept and of duplicated or delayed events, so the INDETERMINATE paths run continuously.
- Durability: paper.db is committed BEFORE the venue emits the reply. A core crash therefore produces exactly the LIVE ambiguity, and the restart resolves it by query against PaperVenue.

Outage gap catch-up:
- At restart, PaperVenue replays [last processed, now] from 1m klines (contract price) and 1m markPriceKlines (the one additive MarketClient read), with adverse ordering:
  - stop before take-profit;
  - an entry fill, then its stop;
  - a gap beyond the trigger fills at the bar open;
  - liquidation before the stop if the mark crosses first;
  - funding at the funding times.
- These fills are flagged gap_replay = true, so PAPER shows the same outage consequences LIVE would.

Separation:
- paper.db is a separate file (an AR-DB-03 row).
- PAPER rows never reach real PnL or a displayed balance (row 135).
- The PAPER book's P4 account is DURABLE (restored from paper.db in S9).
- D-15 does not apply to PAPER, which resumes by itself.

========================================================================
9. TASKS (sequential; each leaves the gate GREEN)
========================================================================

------------------------------------------------------------------------
E0  Guardrails before any Phase 5 code (size S)
------------------------------------------------------------------------
Goal: the scanners, contracts and pins that keep Phase 5 honest exist before the first line.

Files:
- tests/architecture/rules/scope.py (PHASE_5_PACKAGES; PHASE_5_GRANTS = ());
- tests/architecture/test_tripwires.py (4.1 b, with empty pins);
- pyproject.toml (the five contracts of 4.1 c);
- tests/architecture/rules/contracts.py (ContractSpecs, fixtures, NOT_YET_ENFORCED rows re-pointed to their closing tasks);
- tests/architecture/test_import_contracts.py EXTRA_BREAKS;
- new tests/architecture/test_exec_static.py;
- new tests/security/test_write_path_confinement.py (WRITE_TABLE pin against an empty table, plus the refused-by-name list);
- new tests/security/test_no_withdraw_path.py.

Behaviour:
- Static rules (fixture self-tests first, then applied to the Phase 5 packages and the L0 exec modules): the BaseException / bare except ban; no time.sleep, time.time or datetime.now; no random, uuid or os.urandom; no Rung or CODE_CONSTANTS.margin_type import; no "bench"; no refused endpoint literal; no live_authorized persistence name.
- Vacuous passes on the empty packages.

Keys: none.

Tests: a breaking fixture for every rule and every contract.

Mutations:
- a SCOPE-TRADE row added to PHASE_5_GRANTS;
- batchOrders added to WRITE_TABLE;
- `import trader.store` in an execution/dispatch.py fixture;
- `import trader.risk` in a guard fixture;
- the BaseException ban removed.

Acceptance: P5-E0 GREEN.

Must not: write product code or any grant row.

------------------------------------------------------------------------
E1  L0 vocabulary: ids, codes, write outcomes, venue models and ports (size M)
------------------------------------------------------------------------
Goal: every name the rest of the phase uses, pure and pinned.

Files:
- new src/trader_domain/exec_ids.py, venue_models.py, venue_ports.py;
- src/trader_domain/outcomes.py (append NOT_SENT; add classify_write_outcome, WRITE_REJECTED_EXTRA, WRITE_INDETERMINATE_EXTRA and EXCH_CODE_BY_RULE);
- the Phase 4 risk_codes.py (append the Phase 5 codes);
- docs/GLOSSARY.md 2.12 (appended rows);
- tests/unit/execution/test_ids.py, test_write_outcome.py, test_venue_models.py;
- tests/unit/execution/test_oms_properties.py (created, with OP-4).

Public names:
- ClientIdRole (the 15 roles); BookLetter; DispatchPurpose; DispatchKey; client_id(key, role, book, venue, revision) -> str; OWN_CLIENT_ID_RE; Ownership; classify_client_id().
- Venue {FAPI, DAPI}; OrderSide; OrderType {LIMIT, MARKET}; AlgoType {STOP_MARKET, TAKE_PROFIT_MARKET, STOP, TAKE_PROFIT, TRAILING_STOP_MARKET}; Tif {GTC, IOC, FOK, GTX, GTD}; WorkingType; StpMode; RespType.
- OrderRequest, AlgoRequest, CancelRequest, AmendRequest, SettingRequest (frozen, Decimal, explicit STP, never a default price).
- VenueOrder, VenueAlgo, VenueFill, VenuePosition, VenueBalance, VenueConfig, VenueResult(outcome: ClassifiedOutcome, exch_code, snapshot | None).
- VenueCapabilities: algo_query_by_id, algo_push, gtd, close_position_stop {UNVERIFIED, VERIFIED, REFUSED}, algo_params_verified, preplaced_stop = UNPROVEN, dead_man = False, amend.
- VenueReads: order_by_client_id, algo_by_client_id, working_orders, working_algos, positions, balances, fills_since, orders_since, algos_since, liquidations_since, income_window, symbol_config, account_config, position_mode, asset_mode, trading_status, brackets, commission.
- VenueWrites: submit_order, submit_algo, cancel_order, cancel_algo, amend_order, set_leverage, set_margin_type. Each takes a DispatchToken first.
- VenueEvents.events() -> AsyncIterator[UserEvent].
- DispatchToken (constructor private to execution/dispatch.py by static rule).
- Appended codes: RISK.SYMBOL_LOCKED_MANUAL, RISK.STOP_LOOSENING_REFUSED, RISK.STOP_ALREADY_CROSSED (if absent); the NTC members MISSING_PROTECTION, SYMBOL_FROZEN, STOP_LIVE_ACTIVE, EMERGENCY_ACTIVE, EXCESSIVE_SLIPPAGE, ABNORMAL_LATENCY; the 11 EXCH codes; MODE.WIND_DOWN_REDUCE_ONLY. Append only, never inserted mid-list.

Behaviour: sections 5.6 and 6. client_id never exceeds 36 characters and always matches the DOC regex.

Keys: none.

Tests:
- cid golden vectors; regex and length; the ownership regex; the exchange prefixes;
- the cross-book collision property (in P-file 1);
- every row of the write table with its DOC source; -4116 gives STATE_CONFLICT, -5028 gives INDETERMINATE, CONNECT gives NOT_SENT for writes only;
- OP-4 classifier totality: no input gives ACCEPTED without HTTP 200 and no code;
- NOT_SENT is the LAST enum member;
- GLOSSARY 2.12 matches in both directions.

Mutations: M5-13 (WRITE phase classed NOT_SENT), M5-14, M5-15, M5-21, M5-87, M5-88 (NOT_SENT inserted mid-enum), M5-89 (classify_read_outcome reused for writes), and a random cid.

E1 VERIFICATION-PLAN CLARIFICATION (ADOPTED by ROOT 2026-10-25 after
independent authority/oracle review b643ec6b; disposition: .cache/continuation-20261024/
e1-erratum-adoption-and-continuation/ROOT-adoption.json).

The preceding original line stays verbatim as historical provenance. M5-14,
M5-15, M5-21 and M5-87 remain UNRECOVERED/UNKNOWN after retained-plan and bounded
original-path/workflow history recovery. NEW rows below are not their recovered
definitions, aliases, equivalents or prior kills. Receipts b3ba2443/75efd810 stay.

For this E1 source-fault campaign retain the four defined original faults and require
at least eight DISTINCT complete producer faults:

| Required fault ID | Contract violation | Existing designated rejecting oracle |
|---|---|---|
| M5-13 | Partly written bytes are wrongly declared definitely unsent. | tests/unit/execution/test_write_outcome.py::test_transport_fault_is_not_a_read_retry |
| M5-88 | NOT_SENT is inserted before an existing member rather than appended. | tests/unit/exchange_core/test_outcomes.py::test_the_seven_classes_of_the_table_in_order |
| M5-89 | The write response path delegates to the actual read entry point. | tests/unit/execution/test_write_outcome.py::test_write_mapping_is_immutable_and_never_calls_read_classifier |
| E1-KNOWN-RANDOM-CID | Fresh OS entropy replaces a canonical suffix; sole prescribed random-code fault, never production code. | tests/unit/execution/test_ids.py::test_literal_golden_vectors_match_the_independent_codec_and_wire_form |
| NEW E1-CF-01-BOOK-HASH-DOMAIN | Visible book letters conceal a collapsed LIVE-only CID digest domain. | tests/unit/execution/test_oms_properties.py::test_cross_book_client_ids_have_distinct_full_ids_and_digest_suffixes |
| NEW E1-CF-02-SCOPE-ACCOUNT-SEGMENT | After-validator admits a typed scope attached to another venue account. | tests/unit/execution/test_venue_models.py::test_scope_never_coerces_or_mixes_an_account_with_another_segment |
| NEW E1-CF-03-STRICT-DECIMAL-QUANTITY | One quantity field overrides strict Decimal handling; no global schema/default changes. | tests/unit/execution/test_venue_models.py::test_order_money_never_coerces_a_number_or_accepts_nonfinite_quantity |
| NEW E1-CF-04-UNTRUSTED-SNAPSHOT | Untrusted rejection/unknown results can carry native facts. | tests/unit/execution/test_venue_models.py::test_only_an_accepted_result_can_carry_native_facts |


Exact scopes, before/after fragments, source/candidate/test/function hashes and
normative references are in the adopted catalogue, initially proposed at
.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/contract-based-clarification/catalogue-proposed8.json.
After explicit adoption the four NEW IDs replace the four undocumented E1 verification
slots only; historical traceability loss remains. For the E1 part of H5 cite these NEW
adopted IDs/results explicitly, never unknown old IDs as recovered/equivalent/killed.
Other H5 requirements/rows are unchanged. This clarification alone completes neither
H5, E1, Phase5 nor any runtime integration.

Each fault needs valid GREEN baseline, complete actual source mutation, named call
AssertionError or exact pytest.fail.Exception/DID NOT RAISE from the existing oracle,
byte/full-inventory restoration and fresh GREEN restored recheck with identical actual
runtime/profile/collection settings. Syntax, import, collection, setup, type-check,
timeout, unexpected runtime and infrastructure errors get ZERO kill credit. No arbitrary
semantic-exception whitelist, custom Hypothesis settings, replacement generated goldens,
budget/clock/risk-limit/oracle/grant changes or whole gate per fault. Keep actual errors
and survivors, without retrying unfavorable results away.

Count is not reduced: four defined original faults plus four explicit NEW contract
faults, at least eight distinct complete payloads with actual native causality.
All C-01/5.6/E1/AMEND4/5 product requirements, unchanged read-classifier tests, official
E1 source gate after accepted E0 and later phase gates stay binding. Retained cross-book
100-valid property, old OP4x2 actual10k, IDs94, writes426, models148, UserEvent133,
scope56/scanner1 and VenueEvents2 retain exact source/setting qualifications; no new
execution/pass/kill credit is created by this proposal.

Acceptance: P5-E1 GREEN; the read classifier's tests are untouched and green.

Must not: change classify_read_outcome or any existing member or value.

------------------------------------------------------------------------
E2  L0 machines, dispatch plan, journal model (size L)
------------------------------------------------------------------------
Files:
- new src/trader_domain/exec_machine.py, exec_plan.py, exec_journal.py;
- tests/unit/execution/test_order_table.py, test_intent_table.py, test_trade_table.py, test_plan.py, test_journal_model.py;
- tests/unit/execution/test_journal_sink_contract.py (the suite plus the in-memory fake);
- extend test_oms_properties.py with OP-1 and OP-2.

Public names:
- apply_evidence(order, evidence) -> (order, effects); apply_algo_evidence; intent_step; trade_step; Evidence {source R|S|Q|L|T}.
- plan_dispatch(approved, spec: InstrumentRiskSpec, facts) -> DispatchPlan | Refusal.
- plan_protection(trade, fills, capabilities); system_intent(kind, trigger_ref, ...); twap_schedule(approved, depth, keys); cap_price(side, reference, bps, spec).
- DispatchRecord; JournalSink Protocol (reserve, mark_sent, note, load_keys); EjRow; ej_chain_verify; ej_merge.

Behaviour:
- Tables 5.1-5.5.
- Local validation: LOT_SIZE (MARKET_LOT_SIZE for MARKET), tick, PERCENT_PRICE, MIN_NOTIONAL (waived for reduce-only; absent on COIN-M), the GTD minimum of 600 s.
- Time-in-force mapping: C-12, C-13.
- STP per role: C-21.
- Stop trigger tick-aligned toward the entry, on the loss side, short of liquidation (INV-02).
- The plan never raises quantity, side, leverage or margin type (P5-04). A MARKET entry becomes a capped LIMIT IOC (exec.entry.market_as_capped_ioc).

Keys (class H, AI NEVER): exec.entry.market_as_capped_ioc true; exec.entry.gtx_ttl_s 900. exec.entry.gtd_s, resting_allowed and remainder_policy move from deferred.

Tests:
- every edge of the tables; illegal transitions refused;
- the plan goldens per family (BTCUSDT, BTCUSDC, BTCUSDT_261225, TSLAUSDT, XAUUSDT, BTCUSD_PERP, BTCUSD_261225, using the captured P4 rows);
- COIN-M GTC/GTX refused; GTX never sent as GTD;
- the JournalSink contract suite on the fake;
- EJ chain tamper detection.
- OP-1: terminal never left, z monotone, Q > R > S, unknown enum gives UNKNOWN, ABSENT only from UNKNOWN after all the cross-checks.
- OP-2: APPROVED immutable; one dispatch per (ti_, purpose, attempt).

Mutations: M5-10, M5-18, M5-22, M5-23, M5-24, M5-25, M5-34, and "GTX sent as GTD".

E2 VERIFICATION CLARIFICATION (ROOT adopted 2026-10-26; independent proposal bddb4a57, ROOT reviewed source-validity correction):
The numbered labels above remain UNKNOWN; no recovered definition, historical absence, equivalence or kill is asserted. Existing E1 history receipts concern different IDs and are not E2-ID recovery evidence. Preserve these seven UNKNOWN entries in H5 traceability. For the current minimum eight producer-fault verification requirement, use the known original GTX-as-GTD fault and seven explicitly NEW contract faults (not aliases):
- E2-KNOWN-GTX-AS-GTD: A supported GTX resting entry is silently emitted as GTD instead of retaining GTX with explicit Guard TTL.
- NEW-E2-CF-01-TERMINAL-REGRESSION: Matching later native NEW evidence with cumulative0 regresses a previously CANCELED or EXPIRED normal order whose cumulative quantity is also0.
- NEW-E2-CF-02-CUMULATIVE-DECREASE: A later native observation overwrites confirmed cumulative quantity2 with lower1.
- NEW-E2-CF-03-EQUAL-TIME-Q-S-PRECEDENCE: At equal actual native exchange time, lower-priority STREAM contradicts and supersedes the already accepted QUERY state.
- NEW-E2-CF-04-UNKNOWN-ENUM-AS-ACKED: An actual unknown native enum is adopted as ACKED/normal accepted state instead of UNKNOWN.
- NEW-E2-CF-05-ABSENCE-MISSING-CROSSCHECK: UNKNOWN becomes ABSENT despite a required allOrders cross-check still containing the same native client/order identity.
- NEW-E2-CF-06-APPROVED-BODY-REWRITE: A permitted intent transition rewrites the already APPROVED immutable payload, such as approved quantity, from a later supplied body.
- NEW-E2-CF-07-DUPLICATE-DISPATCH-AUTHORIZATION: A second non-idempotent dispatch authorization/send effect is admitted for the exact same native DispatchKey, including its slice and attempt.
The current-source catalogue must bind each complete, distinct producer fault to exact frozen source/test/AST, an independent designated native oracle and runtime/profile/image/gate/locks/inventory. CF01 uses a native CANCELED/EXPIRED order with z0 followed by matching NEW,z0 so a faulty ACKED,z0 remains constructor-valid; ValueError is zero kill credit. Preserve the documented ABSENT late-adoption exception. Require GREEN baseline, exact complete mutation, designated call AssertionError or exact pytest.fail.Exception/DID NOT RAISE, byteexact restore and fresh GREEN same-profile recheck. Syntax/import/collection/setup/type/timeout/unexpected runtime/INFRA failures and no-ops receive zero credit; preserve failures/survivors. Exact catalogue independent review and ROOT native release are still required; this clarification alone runs no campaign and closes no gate. All product rules, table edges, family goldens, native validation, JournalSink/hash tests, OP1/OP2 current-source trial counts, P-file timing, P5-E2 authoritative gate and other H5 obligations are unchanged. No policy, risk limit, default, source oracle, scope grant or runtime setting may be weakened.


Acceptance: P5-E2 GREEN; P-file 1 under 3 s at dev.

Must not: import anything outside trader_domain and the stdlib.

------------------------------------------------------------------------
E3  L0 reconciliation model and user events (size M)
------------------------------------------------------------------------
Files:
- new src/trader_domain/recon_model.py, user_events.py;
- tests/unit/recon/test_compare.py, test_decisions.py, test_quarantine.py, test_user_events.py;
- new tests/unit/recon/test_reconcile_properties.py (P-file 3, RP-2..RP-5 on the pure model).

Public names: ReadSet, compare(local, read) -> ReconVerdicts, protection_join(), DriftRule D1..D16, repair_plan(), ReconReport (null when unknown), build_account_state() (P4 H5-04: reconciled=True, durable=True), normalize_event() -> UserEvent {OrderEvent, AlgoEvent, AccountEvent, ConfigEvent, MarginCallEvent, TradeLiteHint, ListenKeyExpired, StreamState}.

Behaviour:
- Section 7.
- The parsers tolerate unknown and new fields (st, ps, M, ia, S, er).
- Dedupe key: client_id + x + X + z + t + M.

Keys: none.

Tests:
- the decision tables RC-D01-D11, O01-O11, P01-P08 and Q01-Q06, and the drift table;
- event goldens from the DOC field lists;
- RP-2 idempotence (zero requests planned on a consistent state);
- RP-3 permutation invariance;
- RP-4 fail closed (a failed read gives UNKNOWN and places nothing);
- RP-5 monotone NTC.

Mutations: M5-31, M5-45, M5-46, M5-47, M5-55 (cross-type ordering by T instead of E).

Acceptance: P5-E3 GREEN.

Must not: decide anything with a default when a read is missing.

------------------------------------------------------------------------
E4  Store: the first migration, repositories, audit chain, DbJournal, RiskStore (size L; arm64)
------------------------------------------------------------------------
Files:
- new src/trader/store/migrations/0001_core.sql, 0002_paper.sql (paper.db), migrate.py, writer_thread.py, journal_db.py, repos/*.py;
- src/trader/store/__init__.py docstring;
- new src/trader/admin/audit/ (__init__.py naming Phase 5; audit.py with class Audit and the chain; anchor.py);
- docs/ARCHITECTURE.md AR-DB-03 rows (the new tables and the file paper.db);
- tests/unit/store/test_migrations.py, test_repos_*.py, test_audit_chain.py;
- tests/unit/execution/test_journal_sink_contract.py gains the DbJournal parameter.

Tables, from AR-S-17/18/19/11/20/24 with new rows registered first:
- trade_intent;
- dispatch: dk UNIQUE, client_id UNIQUE, kind, venue, symbol, the canonical request without timestamp or signature, request_hash, sign_ts_ms, recv_window_ms, horizon_local_ns, state, outcome_class, exchange_id, journal_source DB/EMERGENCY/VOLATILE;
- "order" (quoted): client_id PK, order_id, algo_id, kind, side, type, tif, qty, price, trigger, reduce_only, close_position, state, pending_op, cum_qty, avg_price, terminal_unfilled_qty, er, last_source, last_exchange_T, origin, purpose, attempt, book, venue, family, margin_asset, limit_set_hash, verdict_id, reservation_id, strategy_version_id, decision_id, live_stage;
- order_event (append-only evidence);
- fill: UNIQUE(venue, symbol, trade_id);
- protection_check, guard_job, position, trade, trade_leg, account_snapshot, income, quarantine, exchange_cursor, reconciliation_run, recon_finding;
- event_outbox, event_cursor;
- audit_log: seq gap-free, ts_ns, actor, component, user, ai_provider, ai_model, action, input_ref, decision, risk_result, execution_result, payload_hash, prev_hash, row_hash;
- audit_anchor, security_event;
- system_state_log, ntc_window, phase_gate, live_authorization (history only), schema_migrations, config;
- risk_limit_set, risk_check, risk_event, risk_state, risk_reservation, scenario_set (H5-08).
- All STRICT; decimal strings; ts_utc_ns; foreign keys on.
- audit_log: UPDATE and DELETE blocked by triggers plus a WriterAuthorizer deny row.

Behaviour:
- Exactly one writer thread owns the WriterConnection, fed from the asyncio loop through a single-worker executor. Readers open mode=ro under the read-only authorizer.
- tx1 and tx2 per section 2 step 4, each a BEGIN IMMEDIATE transaction committed with synchronous=FULL.
- row_hash = SHA-256(prev_hash || canonical payload), using P4 canonical_json.
- The audit row is written before the effect.
- RiskStore and AuditSink implement the P4 Protocols over the chained records.
- No deletion of any row in Phase 5 (C-18).

Keys: exec.journal.db_timeout_ms 500 and db_retry_s 30 move from deferred.

Tests:
- migration on an empty DB, and refusal of a newer schema;
- every UNIQUE and CHECK constraint (book in {BACKTEST, SIMULATION, PAPER, LIVE}; no OBSERVE or SHADOW);
- the chain verifies; a tamper is detected; UPDATE and DELETE are refused;
- a crash between tx1 and tx2 in a child writer killed by SIGKILL (the tests/unit/store support pattern);
- the DbJournal passes the sink suite;
- the P4 records round-trip;
- volume refusal on USB is unchanged (AMENDMENT 3).

Mutations: M5-07 (UNIQUE dispatch key dropped), M5-08 (CAS replaced by a blind update), M5-85 (audit written after the effect), the audit trigger removed, synchronous NORMAL on core.db.

Acceptance: P5-E4 GREEN; arm64 GREEN.

Must not: open core.db outside trader.store; add a live_authorized column; use SQLAlchemy or Alembic (C-17).

------------------------------------------------------------------------
E5  EmergencyJournal, VolatileJournal, emergency configuration, replay (size M; arm64)
------------------------------------------------------------------------
Files:
- new src/trader/execution/__init__.py docstring kept;
- new src/trader/execution/ejournal.py (class EmergencyJournal), volatile.py, emergency_config.py;
- src/trader/admin/audit/replay.py (EJ_REPLAY);
- tests/unit/execution/test_ejournal.py, test_emergency_config.py, test_ej_replay.py.

Behaviour:
- File /data/state/emergency/<boot_id>.ejl, preallocated to exec.ejournal.prealloc_mb, with exec.ejournal.spare_files spares.
- One JSON line per step, fsync before the exchange call, its own hash chain, torn-tail detection.
- Sink chain for safety exits only (stops, re-placement, backstop, emergency, KILL_FLATTEN, LIQ_REDUCE, EXCESS_CLOSE, entry cancels at a gate close): DbJournal (wait at most exec.journal.db_timeout_ms), then EmergencyJournal, then VolatileJournal (reduce-only and protective only).
- Entries and AI actions never fall back (INV-20). They are refused with NTC.AUDIT_UNWRITABLE or NTC.DB_CORRUPTION.
- Emergency configuration slots A/B: written atomically by core whenever a relevant setting changes; names and settings only; mode 0600.
- Replay and merge are idempotent by key and run before the entry gate reopens (EX-18).

Keys: exec.ejournal.prealloc_mb 16, spare_files 1 and retain_days 90 move from deferred.

Tests:
- an fsync spy (fsync before send);
- a torn tail;
- replay idempotence (twice gives the same chain);
- core.db full gives the EmergencyJournal path (unit part of RC-FT23);
- file modes;
- arm64.

Mutations: fsync skipped; replay applied twice changes state; an entry allowed to fall back.

Acceptance: P5-E5 GREEN; arm64 GREEN.

Must not: write a secret; depend on the Store.

------------------------------------------------------------------------
E6  FakeBinance: the independent wire truth model (tests only; size L)
------------------------------------------------------------------------
Files: tests/contract/venue/ with binance_venue.py, venue_transport.py (in-memory HttpTransport), venue_server.py (loopback HTTP/TLS with tls_material.py), venue_stream.py (private user-data endpoint for FakeStreamTransport and ScriptedWsServer), faults.py, wire_facts.py, suite.py (VenueContractSuite), test_fake_fidelity.py (about 120 rows, each citing a BX id or a DOC page), test_fake_determinism.py.

Behaviour (testing report 2.2-2.3):
- Truth model:
  - orders and the separate algo store;
  - -4116 among OPEN orders; -4015; -4120 for conditional types on /order (and on /dapi/v1/order behind the COINM_CONDITIONAL_ROUTE switch, default ALGO);
  - trigger rules; -2021 and -4142; the algo lifecycle;
  - filters from the captured exchangeInfo rows;
  - reduceOnly never increases |position|;
  - closePosition rules behind a switch;
  - STP; fills by script; ACK and RESULT; no avgPrice in place, cancel and modify bodies;
  - cancel -2011 / -2013;
  - leverage -4028, -4161, -2027; marginType -4047 / -4048;
  - listenKey POST, PUT and -1125; the events with DOC field lists, ordered within a type only, with no sequence number; 24 h disconnect; foreign orders; autoclose- and adl_autoclose;
  - one IP weight pool shared by fapi and dapi; order counters for 10 s and 1 min; 429 then 418;
  - signing checks;
  - any /sapi write, transfer or withdraw answers 405 and is recorded.
- The request log records method, path, cid, phase reached, executed yes/no, and the canonical-params hash. Every invariant reads this log.
- Fault plan: DROP_RESPONSE (READ fault, 503 Unknown, -1006, -1007, 408), REFUSE_NOT_EXECUTED (503 Unavailable, -1008, -1001), CONNECT_FAIL, QUERY_LAG, STREAM_DROP/DUP/REORDER/DELAY, LISTENKEY_EXPIRE, DISCONNECT_24H, FILL_SCHEDULE, ALGO_FAULT, FOREIGN_ORDER/POSITION, EXTERNAL_CLOSE, LIQUIDATE, ADL, ACCOUNT_EVENT, CLOCK_SKEW, RATE_429, BAN_418, SYMBOL_RESTRICT, PERMISSION_FLIP.
- Switches for every RV or UNVERIFIED behaviour: COINM_CONDITIONAL_ROUTE, CLOSEPOSITION_RULE, OPENORDERS_INCLUDES_ALGO, PARTIAL_MARKET_FINAL_STATUS, N_COMMISSION_SEMANTICS, ALGO_TRIGGER_CLIENT_ID_FORM, TWO_STOPS_COEXIST, DELIVERY_CANCELS_OPEN_ORDERS.

Tests: fidelity rows; determinism across PYTHONHASHSEED 0/1/4242 in a subprocess.

Mutations (meta, must be killed by the fidelity file):
- F-01: a reused open cid is accepted;
- F-02: a reduceOnly order increases the position;
- F-03: QUERY_LAG is ignored;
- F-04: a "Service Unavailable" request is executed;
- F-05: z decreases;
- F-06: a conditional type is accepted on /order;
- F-07: dapi weight is counted in a separate pool.

Acceptance: P5-E6 GREEN.

Must not: import anything from src except the transport seam types and the L0 models it serialises.

------------------------------------------------------------------------
E7  Transport write path (size M; arm64; needs U1)
------------------------------------------------------------------------
Files:
- src/trader/adapters/base/transport/model.py (HttpMethod += POST, PUT, DELETE; TransportSettings += write_targets, stream_session_targets, empty by default);
- protocol.py (RequestRefusedError check);
- httpx2_transport.py, stdlib_transport.py (fresh connection per write, no automatic retry);
- signing.py (sign the write query with the same payload rule as GET: params in the query string, empty body);
- tests/contract/transport/test_write_contract.py (both implementations, loopback fake_server extended with write handlers);
- scope rows (SCOPE-STREAM for the verb identifiers, exact detail text).

Behaviour:
- A non-GET request not in the allow-lists is refused before I/O.
- Refused connect and TLS failure give NOT_SENT.
- A reset after the head is read, a timeout or 503 Unknown gives INDETERMINATE.
- Exactly one POST arrives on a stale keep-alive scenario, or zero POST with phase CONNECT. This MEASURES whether httpx2 or httpcore2 retry. If either does, disable it in the implementation and prove it.
- Timeout: exec.http.write_timeout_ms.

Keys: exec.http.write_timeout_ms (5000; C-03), exec.recv_window_write_ms (3000, le exec.recv_window_ms), exec.acceptance_margin_ms (1000).

Tests:
- write contract cases on both implementations;
- the allow-list refusal with zero bytes on the wire (recording server);
- signature over the transmitted query;
- canary key never in an exception or log;
- arm64 Ed25519 signed write.

Mutations: a default write target present; keep-alive reused for a write; CONNECT classed INDETERMINATE (liveness); the allow-list check after I/O.

Acceptance: P5-E7 GREEN; arm64 GREEN.

Must not: change GET behaviour or HttpSession; add a dependency.

------------------------------------------------------------------------
E8  Binance trade face, recon reads, endpoint table, live-lock licence (size L; arm64; needs U1)
------------------------------------------------------------------------
Files: new src/trader/adapters/binance/trade_endpoints.py, trade_face.py, recon_reads.py, parse_trade.py, license.py; tests/unit/adapters/binance/test_trade_face.py, test_recon_reads.py, test_parse_trade.py, test_license.py; VenueContractSuite subclasses over the in-memory and loopback FakeBinance; scope rows (SCOPE-TRADE defines; SCOPE-STREAM literals).

Public names:
- WRITE_TABLE and STREAM_SESSION_TABLE;
- class BinanceTradeFace(VenueWrites) for FAPI and DAPI;
- class BinanceReconReads(VenueReads);
- LiveLockOpen (minted only from phase_gate.live_lock_open(passed, keys.phase.live_requires));
- trade_transport_settings(license | None) -> TransportSettings.

Behaviour:
- Sections 4.4 and 4.5.
- Explicit STP, workingType and priceProtect on every request.
- newOrderRespType RESULT for MARKET/IOC/FOK (exec.resp_type.market_ioc_fok).
- clientAlgoId on algos.
- Fill data from order queries or userTrades, never from the place response (DOC CM-UM C.1).
- income by time windows.
- A COIN-M algo request is marked algo_params_verified = False (C-11).
- Without LiveLockOpen, write_targets is empty and every write answers NOT_SENT ("LIVE_LOCKED") before I/O.
- Shares the one RateGovernor and ExchangeTimeSource with the read adapter (built in E11; here a Protocol seam).

Keys: exec.resp_type.market_ioc_fok moves from deferred.

Tests:
- request shapes per venue and family;
- every parser golden;
- the contract suite on both FakeBinance faces with both HTTP implementations;
- LG-6: with phase_gate rows 1..5 only, the production settings hold zero write targets and a write is refused with zero bytes;
- arm64.

Mutations: M5-83 (batchOrders in the table); a licence minted without phase_gate; avgPrice read from the place response (M5-27); a COIN-M algo marked verified.

Acceptance: P5-E8 GREEN; arm64 GREEN; BinanceAdapter, ExchangeAdapter, READ_METHODS and ReadOnlyAdapterView unchanged (their tests green and untouched).

Must not: add any method to the pinned surfaces; construct the face anywhere but tests and trader.sys.service.

------------------------------------------------------------------------
E9  Private user-data streams (size M; arm64; needs U1)
------------------------------------------------------------------------
Files: src/trader_domain/stream_seam.py (StreamAccess.PRIVATE; StreamRoute.PRIVATE); new src/trader/adapters/binance/user_stream.py (class BinanceUserStream: VenueEvents); ws_transport private settings (no change to public behaviour); tests/unit/adapters/binance/test_user_stream.py; tests/contract/stream additions; scope rows (SCOPE-STREAM listenKey, /private); NOT_YET_ENFORCED "private stream / listenKey allow-list" closed.

Behaviour:
- USD-M: POST /fapi/v1/listenKey, then wss://fstream.binance.com/private/ws/<listenKey> (DOC; the old /ws path stopped after 2026-04-23).
- COIN-M: POST /dapi/v1/listenKey, then wss://dstream.binance.com/ws/<listenKey> (DOC; no /private route documented).
- Keepalive PUT every stream.user.keepalive_s. -1125 means POST again. listenKeyExpired means POST, reconnect, FULL.
- Make-before-break rotation at stream.rotate_after_h.
- Silence by ping/pong beyond stream.user.silence_s.
- Never DELETE.
- Events normalised by E3 and buffered until the start sequence's REST read completes.

Keys (class H, AI NEVER): stream.user.keepalive_s 1500 (le 3599); stream.user.silence_s 200.

Tests:
- lifecycle on FakeBinance (keepalive, -1125, expiry, 24 h, rotation overlap with dedupe);
- STREAM_DUP/REORDER;
- the buffer ordering;
- no DELETE request in any log;
- arm64 websockets contract.

Mutations: DELETE listenKey; no resync after a gap (M5-54); silence judged on data frames.

Acceptance: P5-E9 GREEN; arm64 GREEN.

Must not: change the public stream behaviour or the hub defaults.

------------------------------------------------------------------------
E10  VenueCore and SimExchange (size L)
------------------------------------------------------------------------
Files:
- new src/trader_domain/venue_core.py;
- new src/trader/adapters/sim/exchange.py (class SimExchange), scripts.py, settings.py (SimSettings), with the docstring kept;
- tests/unit/sim/;
- VenueContractSuite subclass for SimExchange;
- P-file 1 gains OP-3 (fill conservation);
- scope rows (SCOPE-LATER SimExchange; SCOPE-TRADE defines).

Behaviour:
- VenueCore matches as section 8 (data-agnostic).
- SimExchange adds the virtual clock, scripted or recorded data and the RC 9.1 fault switches (the same names as the FakeBinance fault plan).
- It implements VenueReads, VenueWrites and VenueEvents, with honest capabilities.

Keys: none (sim.* stays deferred; SimSettings is explicit).

Tests:
- the contract suite;
- OP-3: fills never exceed quantity; price at the limit or better and inside the cap; reduce-only never increases |position|; fees linear.
- FM-11 metamorphic: a larger order never gets a better VWAP; mirror symmetry.

Mutations: M5-70 (fill on touch), M5-74 (IOC remainder kept), M5-75 (crossing GTX accepted), M5-78 (reduce-only flip).

Acceptance: P5-E10 GREEN.

Must not: import trader.adapters.binance or a database module (contract AR-P-05-VENUES).

------------------------------------------------------------------------
E11  ExecEngine, dispatch, OMS, rate governor, clock rules, Phase 4 hand-offs (size L)
------------------------------------------------------------------------
Files:
- new src/trader/execution/engine.py, dispatch.py, oms.py, rate.py, intake.py;
- src/trader/bus/outbox.py, timers.py;
- tests/unit/execution/test_dispatch.py, test_oms.py, test_rate_governor.py, test_reservations_handoff.py, test_crash_points.py (in-process SimulatedCrash at CP-1, CP-2a, CP-2b, CP-3, CP-C);
- new tests/unit/execution/test_dispatch_properties.py (P-file 2);
- scope rows (SCOPE-LATER ExecEngine, OMS, Bus, Timers; SCOPE-TRADE calls in dispatch.py).

Public names: class ExecEngine (submit(approved | system_intent) -> ExecutionReport); dispatch(); class OMS; class RateGovernor (lanes PROTECT, EXEC, RECON, DATA); class IntentIntake (origins AI, MANUAL, SYSTEM; book; the manual symbol lock); class Bus; class Timers; ExecutionReport (verified state only; null when unknown; EXCH codes, never raw text or HTTP codes); UNKNOWN_OUTCOME status with the cid.

Behaviour:
- Section 2 steps 3-7.
- A per-symbol execution lock and a per-trade protection lock.
- RISK.POSITION_CONFLICT (one-way: no second ENTER while a trade, a working entry or a reservation exists on the symbol).
- RiskGate.recheck when valid_until has passed or the limit hash, kill state or position changed (H5-02).
- ReservationLedger.mark_dispatched in tx1; apply_fill and release in the outcome transaction; UNKNOWN keeps the whole reservation (H5-03).
- Rate governor: one per account across fapi and dapi; the PROTECT lane is never throttled locally; uses rate.ip_weight_fraction and rate.order_fraction; reads X-MBX-USED-WEIGHT-1M and the ORDER-COUNT headers; on 429 only the PROTECT lane continues; on 418 everything stops until the ban ends.
- Clock rules K1-K4; horizon on every SENT row.
- Outbox events in the same transaction (M§61 names: ORDER_SUBMITTED, ORDER_PARTIAL_FILL, ORDER_FILLED, ORDER_CANCELED, ORDER_REJECTED, ORDER_EXPIRED, ORDER_OUTCOME_UNKNOWN, PROTECTION_*, POSITION_*, TRADE_COMPLETED, RECONCILIATION_*, SYMBOL_FROZEN/UNFROZEN, LIVE_AUTHORIZED/LIVE_STOPPED, EMERGENCY_TRIGGERED, ACCOUNT_ALERT); at-least-once delivery; consumers idempotent by event_id; exchange-derived events never replayed from the outbox (AR-E-04).
- Manual lock: an AI-origin intent on a symbol with a MANUAL trade or working order is refused with RISK.SYMBOL_LOCKED_MANUAL. A MANUAL intent on an AI-owned symbol is refused with RISK.POSITION_CONFLICT (one-way netting).

Keys (class H, AI NEVER; move from deferred unless new): exec.intent.max_revisions 3; exec.report_wait_ms 8000; exec.settle_window_ms 5000; exec.indeterminate.recheck_ms 1000; exec.indeterminate.max_wait_s 60; exec.retry.entry_attempts 0; exec.retry.reduce_only_attempts 3; exec.retry.backoff_ms [200, 400, 800]; exec.fault.unknown_trip_count 3 (new); exec.fault.unknown_trip_window_s 3600 (new); exec.manual.symbol_lock true (new; HUMAN rows only).

Tests:
- the "BUY BUY BUY BUY" test: 20 concurrent identical intents give 1 dispatch;
- RC-FT01 in-process (named test_m78_crash_after_submit_before_response_does_not_duplicate), FT02, FT03, FT04, FT05, FT17, FT20;
- write-ahead order by sink spy (DP-3);
- the governor burst test (protective requests never queue behind data reads).
- P-file 2: a RuleBasedStateMachine over the real ExecEngine, OMS and Recon over the in-memory FakeBinance (through BinanceTradeFace) and the in-memory sink.
  - Rules: submit (including the same decision again), deliver/drop/refuse answers, stream events, fills, query lag, advance clock, crash_at, restart, recon tick, cancel entry, twap slice, foreign order.
  - Invariants DP-1..DP-9 read from the venue request log.
  - stateful_step_count 20-30.

Mutations: M5-01..M5-12, M5-16, M5-17, M5-19, M5-20, M5-68, M5-69, M5-79, M5-80, M5-90; the manual lock ignored.

Acceptance: P5-E11 GREEN; P-file 2 at or under 3 s at dev (lower the step count, never the examples).

Must not: do risk arithmetic (only recheck); call evaluate outside intake; persist anything outside the Store and journal sinks.

------------------------------------------------------------------------
E12  Protection, Guard jobs, settings writes (size L)
------------------------------------------------------------------------
Files: new src/trader/execution/guard.py (class Guard), protection.py, settings_writes.py; tests/unit/execution/test_protection.py, test_guard_jobs.py, test_settings_writes.py, test_crash_points.py (+CP-4, CP-4s); P-file 2 gains the protection invariants.

Behaviour:
- Stop placed after the first fill (algo STOP_MARKET, MARK_PRICE, priceProtect false, cover per C-22).
- Verified within protect.verify_deadline_ms by the three-way join. If not verified at the deadline: reduce-only MARKET close (exempt from -1008 and min notional, DOC).
- Escalation on -2021/-4142, REJECTED, EXPIRED while open, or a TRIGGERING stall (protect.trigger_stall_ms).
- Backstop: mark beyond the trigger for protect.backstop.breach_hold_s with no ALGO_UPDATE progress gives a reduce-only close (role bkp).
- Take-profit: reduce-only LIMIT GTC (exec.tp.kind) or a TAKE_PROFIT_MARKET algo.
- Trailing: TRAILING_STOP_MARKET (activatePrice, callbackRate 0.1-10, DOC algo page; sent explicitly).
- Move protection: tighten through reduce_only_valid; loosen through the full Risk chain or refused (exec.stop.loosen_policy REFUSE).
- Guard jobs: PROTECT, BACKSTOP, BREACH_ACTION, ENTRY_GATE_CANCEL, OUTAGE_POLICY (HOLD_PROTECTED), LIQ_REDUCE (H5-07), KILL (KillCommand from the KillSwitchEngaged outbox event).
- isAutoAddMargin must be false. Guard never adds margin.
- COIN-M protection polled every recon.poll_s.coinm_algo.
- Settings: check_setting_change (H5-05) first; marginType only when flat with BOTH order stores empty (whether algo orders count for -4047 is UNVERIFIED); never lower isolated leverage with a position open; leverage at most min(target, family cap, bracket); read back through symbolConfig before the entry, else the entry is NOT_SENT; -4046 and -4059 count as success only after the read-back; every write audited.
- The position or asset mode is never written.

Keys (class H, AI NEVER): protect.verify_deadline_ms 5000 (C-02); protect.working_type MARK_PRICE; protect.price_protect false; protect.trigger_stall_ms 3000; protect.backstop.enabled true; protect.backstop.breach_hold_s 5; protect.replace.max_gap_ms 2000; exec.stop.loosen_policy REFUSE; exec.tp.kind REDUCE_ONLY_LIMIT; exec.close.method_default MARKET; exec.close.limit_ttl_s 30; protect.liq.reduce_fraction 0.5 (new); recon.poll_s.coinm_algo 10 (new); deadman.enabled false, countdown_ms and heartbeat_s registered but inert (no code path; static rule).

Tests: RC-FT06, FT07, FT08, FT09, FT10; the deadline campaign; the replace-gap campaign; settings cases including a read-back mismatch giving NOT_SENT; the AI_NONE scenario keeps protection.

Mutations: M5-28..M5-40, M5-64..M5-67, M5-81 (Guard imports trader.risk; the contract kills it).

Acceptance: P5-E12 GREEN.

Must not: call evaluate; touch a foreign order or position; use allOpenOrders or countdownCancelAll.

------------------------------------------------------------------------
E13  Recon, the start recovery sequence, AccountReader, RiskState restore (size L)
------------------------------------------------------------------------
Files: new src/trader/recon/recon.py (class Recon), recovery.py, account.py; tests/unit/recon/test_recon.py, test_recovery.py, test_account_reader.py, test_midnight_rebuild.py; P-file 3 gains RP-1 (convergence within 3 passes over the real Recon with SimExchange).

Behaviour:
- Section 7 entire: loops L-A..L-J, the drift table, quarantine, the durability sentinel and N13.
- Start sequence S0-S11.
- AccountReader (H5-04) from reconciled state. Staleness beyond recon.account_max_age_ms gives CALC_FAILURE upstream.
- OperatingFacts and EXCHANGE_FAULT inputs (7.8).
- RiskState restore (H5-08) for every durable book (LIVE and PAPER), with the income time-window rebuild across 00:00 UTC (exchange-corrected clock).
- Signed bracket and commission reloads (H5-09): on a !contractInfo bks event and on a timer, with a cum-continuity WARN. A SYNTHETIC bracket on LIVE gives CALC_FAILURE.

Keys (class H, AI NEVER; new unless noted): recon.max_resolve_s 120; recon.stable_reads_required 2; recon.flat_reads 2; recon.absent.quarantine_s 60; recon.absent.recheck_s 10; recon.periodic_full_s 900; recon.poll_s.positions 30; recon.poll_s.working_orders 30; recon.poll_s.algo_orders 30; recon.poll_s.balance 60; recon.poll_s.symbol_config 600; recon.poll_s.mode_flags 900; recon.poll_s.api_trading_status 300; recon.poll_s.api_permissions 900 (deferred); recon.net.recover_hold_s 30; recon.tol.qty_steps 0; recon.tol.price_ticks 1; recon.tol.balance_fraction 0.0005; recon.tol.balance_min_units "0.01"; recon.tol.liq_price_fraction 0.005; recon.account_max_age_ms 10000; recon.unfiltered_reads_above_symbols 8 (beyond 8 held symbols one unfiltered read of weight 40 is cheaper than per-symbol reads); exec.perm.poll_enabled true and exec.perm.unknown_alert_s 3600 (deferred).

Tests:
- RC-FT11, FT12, FT13, FT14, FT18, FT19, FT21, FT28, FT30 (including the 90 s variant as an example), FT31;
- protect-first order on the request log;
- the midnight-spanning outage;
- RISK.STATE_NOT_RESTORED until S9;
- a host clock jump of minutes at boot (replaces FT16).

Mutations: M5-45..M5-55, M5-17, M5-53; flatten on drift; a foreign position protected.

Acceptance: P5-E13 GREEN.

Must not: submit anything (repairs go through ExecEngine); treat a failed read as empty.

------------------------------------------------------------------------
E14  Execution tools: GTX, IOC/FOK, maximum slippage, TWAP, connection failover (size M)
------------------------------------------------------------------------
Files: src/trader/execution/tools.py (or inside engine.py and exec_plan.py); tests/unit/execution/test_execution_tools.py; test_crash_points.py (+CP-T).

Behaviour:
- GTX: a would-take reject (-5022) is a terminal no-fill, never retried as taker; the reservation is released.
- IOC: the remainder is EXPIRED and the partial fill kept. FOK: a no-fill (-5021) is terminal.
- Maximum slippage:
  - every entry or ADD is a marketable LIMIT IOC with cap = reference x (1 +/- bps/10^4) for the family;
  - the cap is clipped inside PERCENT_PRICE and marketTakeBound;
  - if the hub's best opposite price is already beyond the cap at dispatch: NTC.EXCESSIVE_SLIPPAGE, nothing sent;
  - never applied to reduce-only, protective or emergency closes.
- TWAP (books in exec.twap.books only):
  - triggered when approved notional exceeds exec.twap.depth_fraction_trigger of the visible depth inside the cap;
  - slices = min(exec.twap.max_slices, needed); interval exec.twap.interval_s;
  - each slice its own dispatch key (slice index in the cid hash) and a capped IOC;
  - RiskGate.recheck per slice (the verdict ages out); slice quantity = min(planned, recheck-approved remainder);
  - protection covers the filled quantity after each slice;
  - a gate close, STOP LIVE, kill trip or restart cancels the rest of the schedule;
  - after a crash the schedule is never re-sliced from the original quantity.
- Connection failover: REST only. A write in flight on a failed connection is INDETERMINATE and resolved by query. A new connection never carries the same cid again. No alternative host, and no WebSocket API order entry (BX-ENV-06: not for the first build).

Keys:
- exec.entry.max_slippage_bps.perpetual 15, .delivery 25, .tradfi 30, .coinm 20 (class H, AI NEVER, HUMAN rows only; "proposed default, to be calibrated by evidence");
- exec.twap.books [SIMULATION, PAPER]; exec.twap.depth_fraction_trigger 0.10; exec.twap.max_slices 10; exec.twap.interval_s 10.

Tests: the GTX cross; partial IOC with ledger assertions; FOK; a thin-book fill at or below the cap while the emergency close still completes; TWAP sums at most the approved quantity under CP-T and STOP LIVE mid-TWAP; failover with exactly one order.

Mutations: M5-91 (cap not applied), M5-92 (TWAP crash re-sends a slice), M5-93 (failover resends on the backup connection), M5-94 (GTX coerced), the cap applied to an emergency close.

Acceptance: P5-E14 GREEN.

Must not: enable TWAP on the LIVE book; let any tool raise quantity.

------------------------------------------------------------------------
E15  PaperVenue v1 (size L)
------------------------------------------------------------------------
Files:
- src/trader/adapters/paper/__init__.py (docstring re-owned, C-07);
- venue.py (class PaperVenue), gap_replay.py;
- src/trader/adapters/binance/market_client.py (ONE additive read: fetch_mark_price_klines, fapi and dapi; reuses the existing kline budget and error mapping);
- trader.store repos for paper.db;
- tests/unit/paper/ (FM-01..FM-16) with trimmed captures (depth_btcusdt.json, aggTrades of BTCUSDT, XAUUSDT and BTCUSD_PERP, README line naming .cache/p5-design/testing/raw, 2026-10-15 11:25 UTC);
- VenueContractSuite subclass.

Behaviour: section 8.

Keys (class H, AI NEVER; move from deferred owner 13): paper.latency.source MEASURED_REST_RTT; paper.impact.coefficient 0 (pure walk); paper.queue.ahead_factor 1.0; paper.fault.rate 0.002; paper.seed 1. paper.fee.* stay as Phase 4 registered them.

Tests: FM-01..FM-16 (testing report section 7), including:
- the D-37 parity differential against FakeBinance (latency 0, impact 0, faults 0, static book, MARKET and IOC);
- zero non-GET from PAPER;
- a LIVE-book object never fills on the paper venue;
- the gap catch-up goldens.

Mutations: M5-70..M5-78.

Acceptance: P5-E15 GREEN.

Must not: show or export a paper balance as an account; import trader.adapters.binance (the hub data arrives through an L0 port).

------------------------------------------------------------------------
E16  Sys control: authority, LiveGate, GO LIVE package, STOP LIVE, emergency procedures, emergency mode (size L; arm64; container)
------------------------------------------------------------------------
Files:
- new src/trader/sys/control/ (__init__.py naming Phase 5);
- authority.py (AuthorityState; LiveAuthorization construction);
- live_gate.py;
- golive_package.py (ONE L0-backed function returning exactly the 8 M§77 items, shared by the portal and ctl);
- emergency_mode.py (`python -I -m trader.sys.service --emergency STOP|CLOSE_ALL`);
- src/trader/execution/emergency.py (protect_all, close_all, cancel_entries);
- heartbeat fields in the L8 service (non_flat, last_protect_verified_ns);
- tests/unit/control/, tests/security/test_live_unreachable.py;
- container checks (emergency mode with core.db absent; the flock).

Behaviour:
- LiveGate: 4.2.
- The GO LIVE package shows EXACTLY:
  - exchange;
  - masked account (the key id masked, plus the account and key fingerprints);
  - balance (reconciled, per asset, total at mark);
  - risk per trade, maximum exposure, leverage and daily loss limit (P4 live_summary);
  - withdrawal permission from a FRESH GET apiRestrictions.
- The phrase "LIVE TRADING CONFIRMATION" is compared exactly (case, whitespace and unicode lookalikes refused).
- A LiveAuthorization (lva_) binds the package hash, the LIVE_CONFIRMED limit-set hash, the account fingerprint, the key fingerprint and the boot id. The audit row is written first.
- Voided by: STOP LIVE, restart (memory only), an account or key change, a WITHDRAW event, enableWithdrawals, a DB or audit failure, or limit loosening.
- The same full flow after every restart (U12).
- STOP LIVE: immediate; ENTRY_GATE_CANCEL on LIVE; protection stays; works with core.db unwritable (safety exit).
- Procedures: 7.7.
- Emergency mode:
  - takes the same single-instance flock as core (the L3 sidecar lock) without opening core.db;
  - if core holds the lock, it refuses and points to core.sock;
  - it uses only the emergency configuration, the vault, the trade face (if LiveLockOpen), dispatch over the EmergencyJournal, and Guard;
  - a stop level is never invented without the DB (RC-E01);
  - it exits HALTED.

Keys: none (authority is state, not configuration).

Tests:
- LG-1: the exhaustive 128-row truth table, licence only on the all-true row;
- LG-2: after every restart (in-process) live_authorized is false; zero non-GET for LIVE risk-increasing intents; reductions still reach the LIVE book;
- LG-3: phrase and package content (exactly 8 items);
- LG-5: the static rules;
- RC-FT22, FT23, FT24, FT25, FT26, FT29 on SimExchange;
- EX-T01..T05, T12, T16, T18;
- emergency mode with core.db absent in the container.

Mutations: M5-56..M5-63; package line count 9; phrase case-insensitive; the emergency mode opening core.db.

Acceptance: P5-E16 GREEN; arm64 and container GREEN.

Must not: persist live_authorized; add a second factor or extra package lines; build the auto-trigger in the supervisor (C-16).

------------------------------------------------------------------------
E17  AdminApi on core.sock, service composition, portal wiring, manual intake, minimal ctl (size L; arm64; container)
------------------------------------------------------------------------
Files:
- new src/trader/admin/api/ (__init__.py naming Phase 5; api.py with class AdminApi);
- src/trader_domain/admin_wire.py (the ADMIN client schemas shared by ctl and dash: AR-R-01-IND closed);
- src/trader/sys/service (compose ExecEngine, OMS, Guard, Recon, Bus, Timers, the venues, the RiskEngine and AuthorityState; trade_wiring.py; route the verbs);
- the L8 verb pin test re-pinned to 4.3;
- H1/H2 mutation rows updated ("a verb beyond the pinned Phase 5 list");
- src/trader/admin/ctl new group `core` (status, orders, positions, recon, journal, live stop, emergency stop, close-all and cancel-entries) as a core.sock client through the root wrapper;
- src/trader_dash (STOP LIVE and emergency buttons enabled with one confirmation; account cards from account.subscribe; the GO LIVE button calls live.go and shows the package and the LIVE_LOCKED answer; text "available after all phases pass and the M§77 confirmation");
- tests/unit/admin_api/, tests/unit/dash additions, container checks.

Behaviour:
- 4.3 exactly, with the peer matrix by SO_PEERCRED and the portal paired-device, CSRF and Origin checks (L12).
- Authority verbs write their audit row before the effect.
- The manual intake port exists (IntentIntake origin MANUAL). No manual-order verb is exposed until the Phase 17 Trade page (U4).

Keys: none.

Tests:
- the peer matrix on a real socketpair (trader 1000 refused on every verb; deploy only status, live.stop and emergency.stop);
- the verb list pinned;
- wire schema round trips;
- the portal flows on a fake core;
- container: trader cannot connect to core.sock, portal can, deploy can only use its verbs;
- ctl core commands on a fake core.

Mutations: M5-60 (GO LIVE from uid 1000), a verb added beyond the list, the CSRF check removed, M5-84 (a raw exchange code reaches a report).

Acceptance: P5-E17 GREEN; arm64 and container GREEN.

Must not: give trader uid 1000 any core.sock access; expose a margin, leverage, mode, transfer or credential verb.

------------------------------------------------------------------------
E18  Early-brain PAPER intake on tool.sock (size M; container; ONLY with the user's yes to U3)
------------------------------------------------------------------------
Files: src/trader_domain/tool_wire.py; tool.sock server in trader.sys.service (an exact SCOPE-NET row only if the L8 server module cannot be reused); tests/unit/service/test_tool_sock.py; container checks.

Behaviour:
- uid 1000 only, by SO_PEERCRED.
- ONE verb, intent.submit: a strict TradeIntent JSON (parse_float=Decimal) for the PAPER or SIMULATION book. Any LIVE book is refused with NTC.LIVE_NOT_AUTHORIZED.
- Flow: RiskEngine.evaluate, then ExecEngine.
- It returns the RiskVerdict codes and the ExecutionReport (EXCH codes, UNKNOWN_OUTCOME with the cid; never raw text).
- No safety_exit, no resume, no NTC clearing, no limit read or write.
- Rate-limited per minute (exec.intake.ai_max_per_min 10, class H, AI NEVER).

Tests:
- schema strictness;
- LIVE refused;
- peers other than 1000 refused;
- the M§78 scripted agent through tool.sock on PAPER: one order per ti_;
- container: trader can reach tool.sock and not core.sock.

Mutations: LIVE accepted; the peer check removed; a free-text field driving the side.

Acceptance: P5-E18 GREEN; container GREEN.

Must not: call any AI provider; create a path to LIVE; expose any other verb.

------------------------------------------------------------------------
E19  Campaigns, real-kill tests, exit keys (size M; arm64; container)
------------------------------------------------------------------------
Files:
- tests/sim/test_campaign_rc.py and test_campaign_ex.py (table-driven, every scenario under every switch variant);
- tests/sim/test_exit_keys.py;
- tests/integration/execution/test_crash_kill.py and child_core.py;
- the RC-FT01 request-log golden (full text plus sha256).

Behaviour:
- The Phase 5 gate set (C-06): RC-FT01..FT15, FT17..FT26, FT28..FT31; the clock-jump variant; EX-T01..T05, T07..T09 (preplaced_stop UNPROVEN only), T12, T15, T16, T18.
- RC-U01..U08 asserted after every run.
- Real SIGKILL tests:
  - FakeBinance's loopback server lives in the PARENT;
  - the child core (Store on the ext4 basetemp, DbJournal, real transport) prints "REACHED CP-x" through a test-only wrapper and is killed by pidfd;
  - a second child restarts and reconciles.
  - Cases: CP-1, CP-2a, CP-2b, CP-3, CP-4, CP-4s, CP-C, a kill during repair, and a kill-9 loop of 20 at random points.
- The router power-cut model: the venue keeps matching while core is down; the host clock jumps on restart; D-15; protect-first; resting entries cancelled; day-start rebuild across 00:00 UTC.
- Exit keys: duplicate_orders = 0; unprotected_after_recovery = 0; live_writes_enabled = false (transport spy on the PRODUCTION wiring: zero non-GET requests to any non-loopback origin); required_sim_contracts = all AR-DEMO-02 SIM cases.

Tests: as above; the M§78 test exists in BOTH forms (in-process from E11, real kill here).

Mutations: M5-03 and M5-06 re-run against the kill tests; the golden changed by a reordering.

Acceptance: P5-E19 GREEN; arm64 and container GREEN.

Must not: use sleep; reach any network other than loopback.

========================================================================
10. HARDENING ROUND (after E19; independent adversaries who did not write the code)
========================================================================

H1 Duplicate-order adversary (size M)
- Tries to obtain two exposure-carrying orders for one intent, or two POSTs with one cid:
  - concurrency (20 identical intents, interleaved restarts);
  - every crash point crossed with every response fault and QUERY_LAG {0, 3 s, 12 s, 90 s as the residual example};
  - a second core instance (flock);
  - emergency mode racing core;
  - a lost commit plus deterministic-id recomputation (N13);
  - TWAP crash; failover;
  - a manual and an AI intent racing on one symbol;
  - PAPER fault injection at 10x the rate.
- Every defect is fixed at the owning file with a regression test; at least 8 new mutations.

H2 Unknown-state recovery adversary (size M)
- The kill -9 loop at 200 on the real child core.
- The power-cut model with minute-scale clock jumps.
- A lying flush (delete the last committed dispatch row: the sentinel must trip).
- A stream gap during the outage; a 418 during recovery.
- Emergency mode with core.db absent, corrupt or full.
- An EmergencyJournal torn tail; a midnight-spanning outage.
- PAPER gap catch-up against recorded klines.
- At least 8 new mutations.

H3 Write-path containment adversary (size M)
- Tries to send any non-GET to a production origin from: ctl, the portal, Recon, Guard directly, preflight, marketcheck, tool.sock with a LIVE book, the PAPER path, emergency mode without LiveLockOpen.
- Tripwire mutations:
  - a SCOPE-TRADE row outside the named files;
  - batchOrders or listenKey DELETE added to a table;
  - a default write target;
  - a licence minted outside license.py or without phase_gate;
  - live_authorized persisted;
  - GO LIVE from uid 1000 or 1003;
  - phrase variants;
  - a 9th package line.
- The secret canary through every write and failure path (stdout, stderr, caplog DEBUG, exception text with locals, journal rows, audit rows, ReconReport, request_hash).
- Container checks C1-C4 re-run with core.sock and tool.sock.
- At least 8 new mutations.

H4 Reconciliation drift adversary (size M)
- Generated divergences: missed fills, external close, liquidation, ADL, foreign orders and positions, leverage / margin / mode changes, balance flows, WITHDRAW, delivery settlement, TradFi closed-session silence, a late order after ABSENT, a durability violation.
- Required: convergence within 3 passes; never flatten on drift; never touch foreign; idempotent; fail closed on any failed read.
- At least 6 new mutations.

H5 Mutation round (size M)
- Every M5-01..M5-94 row of the test strategy, F-01..F-07, and every H1-H4 mutation (at least 25 new): one line each with the killing test id.
- Survivors are fixed in the tests.

V Final verifier (read-only, size S)
- The strict gate on x86_64, twice; arm64; container.
- The thorough exit (HYPOTHESIS_PROFILE thorough for the three property files only: about 9-15 min once).
- Scope scan:
  - no production write reachable without LiveLockOpen;
  - WRITE_TABLE exact;
  - no SCOPE-TRADE row outside the named files;
  - no withdraw or transfer path;
  - no OBSERVE/SHADOW, Rung or ISOLATED-constant read.
- git status and diff read-only: no stray files, caches or secrets.
- The report matches the code.
- Then the lead asks the user to run the acceptance checks of section 15 and to approve closing Phase 5.

========================================================================
11. HAND-OFF INTERFACES
========================================================================

To Phases 6-8 (providers) and 9 (multi-AI routing and ensemble):
- HO9-01: the TradeIntent intake (IntentIntake origin AI). The TOOL channel: tool.sock from E18 if built, otherwise Phase 6 builds the ToolGateway on the same intake. AI never reaches core.sock.
- HO9-02: ExecutionReport schema (verified state, null when unknown; tool_status mapping OK, REJECTED_BY_RISK, MODE_BLOCKED, SYMBOL_FROZEN, EXCHANGE_DEGRADED; UNKNOWN_OUTCOME with the cid; never raw exchange text or HTTP codes, RC-U06).
- HO9-03: decision linkage for M§63: decision_id goes to trade_intent, then the verdict (APPROVED, APPROVED_CLIPPED or REJECTED with codes), then the orders, then the fills, then the trade. A join query gives "Risk Engine APPROVED, Execution FILLED". SYSTEM-origin orders carry a SYSTEM decision record (job id, trigger_ref), never null and never mistaken for an AI decision.
- HO9-04: the audit row fields ai_provider and ai_model are filled by Phases 6+. They are null in Phase 5.
- HO9-05: the "AI available" fact into OperatingFacts. HOLD_PROTECTED is already built; the AAL itself is Phase 9.

To Phase 10 (opportunity detection, every pair):
- HO10-01: a read port SymbolExecState (frozen, quarantined, manual-locked, reduce-only, delivery-cutoff and TradFi-session symbols) so the scanner skips them.
- HO10-02: capacity facts:
  - conditional-order slots used of 200 account-wide on USD-M (DOC 2025-12-29);
  - MAX_NUM_ALGO_ORDERS 20 per symbol on dapi (LIVE; possibly stale);
  - order-count and weight headroom from the governor.
- HO10-03: the reconciliation weight scales with HELD and WORKING symbols, not the universe. The scanner's market data stays on the public streams.

To Phase 11 (position management):
- HO11-01: primitives on the same journal, ids and reconciliation:
  - REDUCE (a fraction in (0, 1));
  - CLOSE (reduce-only MARKET, or LIMIT with exec.close.limit_ttl_s);
  - ADD (through Risk);
  - MOVE_PROTECTION (tighten or loosen);
  - CANCEL_ORDER (own non-protective, by id);
  - REPLACE_ORDER (LIMIT amend with modifyId; queue position lost; a crossing GTX amend cancels).
  Each returns an ExecutionReport. The reduce-only path rejects only with REDUCE_ONLY_REQUIRED.
- HO11-02: trade state_ver; MANAGE trigger events (fills, STOP_TRIGGERED, PROTECTION_MISSING at P0, LIVE_STOPPED wind-down); exit reason fields (group A from decisions, group B from code).
- HO11-03: wind-down after STOP LIVE uses these primitives (MODE.WIND_DOWN_REDUCE_ONLY).

To Phase 12-13 (backtest, paper trading):
- HO13-01: VenueCore (L0) for trader_lab and the calibrated paper.
- HO13-02: PaperVenue seams: fill_model_version; paper.* keys; the latency source; the impact coefficient; the queue factor; the fault rate.
- HO13-03: the aggTrade feed and a queue model are Phase 13 additions (public data).
- HO13-04: the paper product (PaperBroker name reserved); paper results stay UNCALIBRATED until Phase 13 (M§83).
- HO13-05: "shadow trading" = the PAPER book running beside LIVE on the same intents. The book is in the ti_ hash, so twins never collide.

To Phase 17 (portal and dashboard):
- HO17-01: read verbs: account.snapshot, account.subscribe, orders.list, fills.list, protection.status, recon.report, journal.tail, live.status, risk.status (P4 Portfolio.metrics; the Trading Center and Overview of M§62).
- HO17-02: write verbs per 4.3. live.go answers LIVE_LOCKED until phase_gate rows 1..19.
- HO17-03: the manual order verb (orders.manual.submit, paired device only, LIVE only after GO LIVE) over IntentIntake origin MANUAL and the symbol lock (row 136).
- HO17-04: notification events from the outbox (alert channels are Phase 17 / M§82).
- HO17-05: the GO LIVE package function (8 items).

To Phase 18-19 (security hardening, crash recovery):
- HO19-01: `core --emergency STOP|CLOSE_ALL`; heartbeat non_flat and last_protect_verified_ns. The supervisor CRASH_LOOP auto-trigger and the watchdog are Phase 19 (C-16).
- HO19-02: the EmergencyJournal and the emergency configuration slots; EJ_REPLAY.
- HO19-03: the durability sentinel; the router drills (kill -9 at every journal state, power cut, restore drill) must pass with no Phase 5 code change.
- HO19-04: audit anchoring cadence (runtime.audit.anchor_interval_min, Phase 18).

========================================================================
12. RUNTIME COST
========================================================================

Gate (estimates from the testing report; LIVE baseline L5 run-0002: pytest legs 832.7 s and 834.3 s, 15,773 passed per leg):

| Item | Added per leg | Basis |
|---|---|---|
| Three property files (x3 for the seeded reruns) | +15-25 s | toy machine 7.9-10.3 ms per example (LIVE, Windows); the real code assumed 3-6x heavier |
| Example unit tests (900-1,300) | +8-12 s | |
| FakeBinance fidelity and the in-memory contract | +2-4 s | |
| Loopback TLS write contract, both transports | +10-20 s | about 60 cases x 2 |
| Sim campaigns (about 130 runs, virtual time) | +8-15 s | |
| Real-kill tests (about 10) | +15-25 s | child boot 0.68 s import cost measured on Windows; Linux UNVERIFIED |
| Architecture and security | +5-8 s | |
| Total | +65-110 s | about 14 min becomes 15-16 min; the legs run in parallel |

Other runs:
- Thorough exit: 9-15 min once.
- arm64 spot additions: +1-3 min.
- Mutations: about 125-150 container runs of 0.5-1 min each, so 1.5-2.5 h spread over the tasks and H5.
- The H2 kill loop at 200: about 7 min.

On the router (UNVERIFIED until measured, U13):
- Disk:
  - 2 fsyncs per order (tx1, tx2) plus 1 per outcome;
  - the fsync p99 on the SanDisk SSD Plus is unknown;
  - core.db growth about 3 KB per order (6-8 rows), so about 3 MB per 1,000 orders; no deletion in Phase 5.
- Weight (DOC weights, 6 held symbols):
  - steady state about 55/min fapi plus about 20/min dapi, about 75/min in total, against the governor share 0.5 x 2400 = 1200/min;
  - the startup FULL is about 600 within one minute;
  - beyond 8 held symbols the unfiltered reads (40) replace the per-symbol reads.
- Orders: an entry cycle costs 2-3 order counts against 300/10 s and 1200/min (shared by UM, CM and the user's own app activity).
- CPU and memory: event-driven, no polling loops beyond the timers; expected to be small next to the Phase 3 hub. Not measured.

========================================================================
13. CONFIGURATION KEYS (all class H, AI reach NEVER, label "proposed default, to be calibrated by evidence")
========================================================================

Moved from deferred.py:
- exec.intent.max_revisions, exec.report_wait_ms, exec.http.write_timeout_ms (5000), exec.settle_window_ms, exec.indeterminate.*, exec.retry.*, exec.resp_type.market_ioc_fok;
- exec.entry.resting_allowed, exec.entry.gtd_s, exec.entry.remainder_policy;
- exec.stop.loosen_policy, exec.tp.kind, exec.close.*;
- protect.verify_deadline_ms (5000), protect.working_type, protect.price_protect, protect.trigger_stall_ms, protect.backstop.*, protect.replace.max_gap_ms;
- deadman.* (inert);
- exec.journal.*, exec.ejournal.*;
- recon.poll_s.api_permissions, exec.perm.*;
- paper.* (C-07).

New:
- exec.recv_window_write_ms 3000; exec.acceptance_margin_ms 1000;
- exec.entry.market_as_capped_ioc true; exec.entry.gtx_ttl_s 900;
- exec.entry.max_slippage_bps.{perpetual 15, delivery 25, tradfi 30, coinm 20} (HUMAN rows only);
- exec.twap.{books, depth_fraction_trigger, max_slices, interval_s};
- exec.fault.unknown_trip_count 3, exec.fault.unknown_trip_window_s 3600;
- exec.manual.symbol_lock true (HUMAN rows only);
- exec.intake.ai_max_per_min 10 (E18);
- protect.liq.reduce_fraction 0.5;
- the recon.* set of E13;
- stream.user.keepalive_s 1500, stream.user.silence_s 200.

Stay deferred: protect.preplace.* (UNPROVEN), protect.watch.* (19), sim.*, runtime.* (17-20).

Each task regenerates config/settings/defaults.export.toml and appends GLOSSARY 2.14 one-liners. A consistency rule: exec.recv_window_write_ms <= exec.recv_window_ms, and exec.settle_window_ms <= protect.verify_deadline_ms.

========================================================================
14. DECIDED BY THE PLANNER (no user question needed)
========================================================================
- C-01..C-38 above.
- In particular:
  - deterministic client ids;
  - the separate write classifier;
  - EmergencyJournal adopted;
  - the two licence levels;
  - no live_authorized persistence;
  - D-15 kept (the Linux plan's recommended default "Keep D-15", applied under the user's standing instruction to take recommended defaults);
  - numbered SQL migrations;
  - by-id cancels only;
  - closePosition-first stop cover;
  - per-role STP;
  - TWAP off for LIVE until validated;
  - the supervisor auto-trigger in Phase 19;
  - COIN-M fail-closed for LIVE until its algo parameters are re-read in the official docs.

========================================================================
15. OPEN QUESTIONS FOR THE USER (recommended default in brackets) AND THE PHASE 5 ACCEPTANCE CHECKS
========================================================================

U1. New exchange surfaces.
- The listenKey POST/PUT on fapi and dapi and the two private streams.
- The new signed GETs of section 4.5.
- The order, algo, leverage and marginType write code, which stays disabled by the live lock until Phase 19.
[Yes, asked once at the Phase 5 approval with this list.]

U2. Resting entries on the router.
- RD-Q-33 allows them. A resting order can fill while the router is off, with no stop until it returns; four power cuts are logged.
[Keep them for PAPER/SIMULATION: USD-M GTD 900 s and GTX with a 900 s Guard TTL; COIN-M IOC/FOK only. Ask again at the M§77 screen before CONTROLLED LIVE.]

U3. Early-brain decisions as PAPER orders right after Phase 5 (task E18: tool.sock, PAPER and SIMULATION only, LIVE refused).
[Yes. This matches his row "paper first as soon as Phases 4 and 5 exist".]

U4. Manual orders.
- Phase 5 builds the intake and the symbol lock: a symbol with his manual position or order is locked for the AI, and the AI never changes his manual positions.
- The Trade-page order button arrives with Phase 17 and works only after GO LIVE.
[Yes, confirming the recommended default of row 136.]

U5. Portal controls now.
- STOP LIVE, Emergency Stop, Close All and Cancel Orders are enabled through core.sock.
- GO LIVE is visible, shows the 8 items, and answers "locked until all phases pass".
[Yes.]

U6. Which devices may use authority verbs (GO LIVE later, RESUME, limit change, resolve)?
[Any device he paired (laptop and phone), with a typed confirmation, plus the RouterOS shell. Risk-reducing verbs also via `ssh deploy@... emergency stop`. Advice: before GO LIVE can ever work (Phase 19), re-create the phone's WireGuard peer whose keys were pasted in chat.]

U7. A liquidation of our position trips EXCHANGE_FAULT (new entries wait for his RESUME).
[Yes.]

U8. Quarterly contracts: let held positions settle at delivery, or close them before?
[Settle. Phase 4 already blocks entries 48 h before delivery, and Phase 11 may close earlier by decision.]

U9. The dead-man switch (countdownCancelAll).
[Off. Whether it also cancels the protective stops is undocumented, and no supervised check is allowed.]

U10. Position mode and asset mode.
[Never written by the program. If hedge mode or multi-assets is found, entries are refused and he is told.]

U11. Maximum slippage on entry, user-owned.
[15 bps crypto perpetuals, 25 quarterly, 30 TradFi, 20 COIN-M; never applied to protective or emergency closes.]

U12. After every restart, GO LIVE repeats the full M§77 screen (8 items and the phrase).
[Yes. The balance it confirms changes, and D-15 already pauses LIVE.]

U13. Router measurements, user-run and read-only, at the Phase 5 close: clock offset and round trip from inside the container; NVMe fsync p99 with a throwaway script under /data/selftest; time from power restore to the container RUNNING.
[Yes.]

User actions (not decisions):
- Before any TradFi LIVE entry, he signs the TradFi-Perps agreement himself in the Binance app. The API call POST /fapi/v1/stock/contract is an acceptance of terms, and the program never makes it. The error code when it is unsigned is UNVERIFIED.
- A UPS for the router (pending).

Phase 5 acceptance checks for the user (after V):
- `ssh deploy@172.31.0.2 status` shows core RUNNING with the recon state.
- The portal shows his real account from the user-data stream (needs U1 and the container key).
- `trader-ctl core recon` shows MATCH against his real account.
- STOP LIVE and Emergency Stop answer and write audit rows (no-ops on a flat account).
- GO LIVE shows the 8 items and answers "locked until all phases pass".
- If U3 is yes: PAPER orders from the early brain appear in `trader-ctl core orders`. The portal never shows a paper balance as his account.

========================================================================
16. WHAT CAN RUN IN PARALLEL NOW (the user's question)
========================================================================

The tree is busy. Port chunk A is running, and then Phase 4 A/B and port B/C edit the same tripwire, contract, pyproject, keys, store and transport files. Phase 5 code therefore cannot start in parallel; its order is fixed after port chunk C. Whether two linux_gate runs can coexist is UNVERIFIED.

Safe now, because they touch no tracked file:
- P1: an investigator re-reads the official Binance pages for the UNVERIFIED facts below and records them under .cache/p5-design/verify/:
  - the COIN-M algoOrder parameters and the -4120 date;
  - where COIN-M algo updates arrive;
  - the "settlement_autoclose-" prefix on fapi/dapi;
  - whether delivery cancels open orders;
  - the countdownCancelAll algo scope wording;
  - the TradFi agreement error code;
  - whether there is one listenKey per account or per key.
  Web reading only.
- P2: draft the FakeBinance wire_facts rows (BX id, request, state, expected answer) and the RC-FT / EX-T expected-outcome tables as data files under .cache/p5-design/tables/. E6 copies them into tests.
- P3: the user's own router items: the UPS; the U13 measurements if he wants them early (read-only, labelled commands from the lead); deciding U1-U13.
- P4: the already-running design workflows (brain design, AI CLI installs) continue.

Not in parallel: anything that edits src, tests, config, docs, scripts, deploy or pyproject.

========================================================================
17. UNVERIFIED FACTS CARRIED TO THE GO LIVE PACKAGE (AR-DEMO-02: proven only against documented behaviour)
========================================================================
- closePosition parameter rule (BX-ALG-06 contradicts itself).
- Whether openOrders includes algo orders; whether two stops can coexist on one position (BX-PROBE-06).
- The countdownCancelAll algo scope (BX-CXL-06).
- The REST query lag bound after an accept (RC-A12).
- Whether -5028 guarantees no order.
- The COIN-M algo parameters, the ALGO_UPDATE delivery, a single-algo GET, and the -4120 date.
- The "settlement_autoclose-" prefix on fapi/dapi; whether delivery cancels open orders.
- The algo-trigger child clientOrderId form.
- Whether httpx2 or httpcore2 retry a POST on a stale connection (MEASURED in E7, not unverified after it).
- The TradFi agreement error code; reduce-only acceptance during NO_TRADING.
- One listenKey per account or per key.
- Whether STP acts on a triggered algo order.
- The partial-MARKET final status; whether the stream commission n is per fill or cumulative.
- The router: NVMe flush honesty and ext4 barriers; the RTC across a power cut; the container round trip and clock offset; the time to RUNNING after power restore.
- Whether one key covers COIN-M with the same Futures permission (readme row 87). It is verified by a signed READ once the container key exists.

========================================================================
AMENDMENT 1 2026-10-15: USER DECISIONS AFTER THIS PLAN, AND THE TECHNIQUES TRIAGE
========================================================================
Bind every task they touch. Sources: docs/spec/readme-answers.md rows "Phase 5 plan and its defaults" (U1-U13 taken with the recommended defaults), "The bot trades every pair", "A brain that is down must not cost the opportunity", "Manual trading page and every Binance pair", "Live account like Binance, no simulated balance shown", "Brain plan and its defaults" and "Techniques list triaged".
- The universe is every tradable pair of the four families; the order manager must not assume a fixed symbol list; per-pair liquidity limits live in the Phase 4 engine (its AMENDMENT 1).
- Live account display: the user-data stream feeds the portal's real-account cards (available, wallet and margin balance, unrealized PnL at mark, realized today, positions, orders) live; nothing paper is ever shown as his balance.
- From .cache/techniques/TRIAGE.md section 3 "Phase 5" (all eleven items apply): price-capped marketable LIMIT IOC/FOK entries with a per-symbol cap under a user-owned ceiling (reduce-only, emergency and kill exits exempt); a deterministic slicing policy from book depth, not chosen by the AI, inside the shared order budget; GTX entries need an engine-side time-to-live because GTX and GTD cannot be combined (this overrides EX-34 where they conflict); a trailing stop is an ADDITIONAL reduce-only TRAILING_STOP_MARKET algo order and never replaces the fixed STOP_MARKET; the WebSocket API as the secondary order path, switching only after the first order is resolved by query with the same clientOrderId; the rate governor at 50% of each pool with budget reserved for reduce-only orders and cancels; a pre-trade cost estimate that refuses or slices a trade whose expected cost eats the expected edge; selfTradePreventionMode on every order; the fault-injection suite including a PPPoE re-dial with an IP change and a router reboot mid-order; the watchdog never opens hedges; an Almgren-Chriss schedule only as a later candidate.
- Brain hand-off (.cache/brain-design/PLAN.md section 10) is part of this plan: idempotent ingest of the brain journal, decision_id on every order, a minimal internal paper book never displayed as his balance, RiskGate wiring, AdminApi for brain settings, the manual-symbol lock, ai_outage HOLD_PROTECTED. Phase 5 code runs after brain task B12, or serialised with it by the lead.

========================================================================
AMENDMENT 2 2026-10-15 (the user): NOTHING TRADES WITHOUT THE BRAINS
========================================================================
Source: readme-answers row "Nothing trades without the brains"; P4 AMENDMENT 3; brain plan AMENDMENT 4. The order manager carries `authority_ref` from the intent through the approved intent to the order journal, and refuses to dispatch an entry or increase of an AI book whose approved intent lacks it (defence in depth after the Risk Engine). Risk-reducing orders, protective orders, the kill switch, emergency closes and the user's manual book never need it.

========================================================================
AMENDMENT 3 2026-10-15 (the user): ONE PRESS OF GO LIVE; LIVE SURVIVES RESTARTS; THE LADDER CLIMBS BY ITSELF
========================================================================
Source: readme row "One press of GO LIVE, then the bot runs everything"; P4 AMENDMENT 4.
- U12 is REPLACED: the M§77 screen and the phrase are done ONCE, at the first GO LIVE. The LiveAuthorization (lva_) becomes DURABLE (sealed in the store, hash-chained with the audit) and survives restarts and power cuts; the boot id leaves its binding. After a restart core runs the start recovery sequence (E13): reconciliation with Binance, protective orders verified, clock and data checks; when all pass, LIVE resumes by itself and he gets a notice; when one fails, entries stay blocked and he gets an alert.
- The authorization is still VOIDED by: STOP LIVE, an account or key change, enableWithdrawals or a WITHDRAW event, a DB or audit failure, a loosening of his limits, and the max_total_loss_fraction stop (P4 AMENDMENT 4); a new GO LIVE then needs the M§77 screen again.
- The real-money ladder (P12 Q15) needs no separate consent: it is part of the single GO LIVE. Steps up happen when the code criteria pass and the brains' discussion does not object; steps down are immediate.
- Tests: a restart with a durable lva_ resumes LIVE only after E13 passes; each voiding event voids it; a forged or edited lva_ row fails its hash.
- (same day) NO TYPED PHRASE: by his amendment of M§77 (RULES-PRECEDENCE.md) GO LIVE is one press of a button on the GO LIVE page, which DISPLAYS the package (exchange, masked account, reconciled balance, risk per trade, maximum exposure, leverage, daily loss limit, withdrawal permission from a fresh apiRestrictions read). The phrase comparison is removed; the lva_ binds the displayed package hash and the press. A press is accepted only from the GO LIVE page itself (never from another page or an API without the page's fresh package hash), so a stray tap elsewhere cannot start live trading.
- (2026-10-16) FULL AVAILABLE BALANCE (readme row "The bot trades with the full available balance"): for accounts below 1,000 USD the ladder fraction is 1.0 from the first trade; the capital is the whole available balance of the futures account; every hard limit applies to it. The automatic ladder applies only above 1,000 USD unless he says otherwise.


========================================================================
P5 AMENDMENT 4 2026-10-16 (multi-venue: Binance + Bybit + OKX; source .cache/mv-design/PLAN.md section 4.11)
========================================================================
**P5 AMENDMENT 4 (before E0).**
- E1:
  - no Venue {FAPI, DAPI}; use ContractVenue (segment) plus VenueId;
  - cid = role3 + book + attempt2 + 26 Crockford base32, 32 characters with no dash; OWN_CLIENT_ID_RE = ^(ent|add|rpl|red|cls|stp|tkp|trl|emg|bkp|brc|lqr|xsc|kfl|man|drl|lgu)[LPSB][0-9]{2}[0-9A-HJKMNP-TV-Z]{26}$, with drl (drill) and lgu (leg unwind) appended;
  - venue order and algo ids are strings;
  - VenueCapabilities gains margin_mode_scope {PER_SYMBOL, PER_ORDER, ACCOUNT}, ack_semantics {SYNC_STATE, ASYNC_ACCEPT}, attached_stop, conditional_store {SEPARATE_ALGO, SAME_STORE}, qty_unit, price_band, gtd, post_only_tif and dead_man;
  - each adapter has its own write-outcome classifier returning the L0 OutcomeClass;
  - exchange-generated ownership (liquidation, ADL, settlement) is set by each adapter from venue fields.
- E2: the order machine gains ACCEPTED_PENDING for ASYNC_ACCEPT venues. E3: the recon model is keyed by VenueId, and OKX ABSENT is decided by fills (2 h retention, DOC L12481).
- E4: rows carry venue_id; locks are per (venue_id, symbol).
- E7: HttpRequest gains a body (bytes plus content type; JSON for Bybit and OKX); write_targets (method, origin, path) are per venue; signing goes through the HttpRequestSigner Protocol (MV5).
- E8: license.py lives in trader/adapters/base/; WRITE_TABLE is per venue; tests/security/test_write_path_confinement.py pins the union.
- E9: one user stream per venue behind VenueEvents. E10: VenueCore takes a VenueProfile (MV20).
- E11: the RateGovernor and the K3 clock gate are per VenueId; tx1 holds the RouteRecord.
- E12: settings writes per venue. E13: S5-S8 run per venue in parallel. E15: PaperVenue per VenueId, keyless.
- E16: lva_ is global and vau_ is per venue (C12); the GO LIVE package keeps its 8 items with per-venue sub-rows. E17: VenueRegistry composition (MV21) and the venue.* verbs (MV22).
- U10 is amended for Bybit and OKX only (C4). U9 stays off on all venues (C24).
- "No credential verb" becomes "no plaintext-credential verb; sealed intake only".
- (2026-10-16) REFINEMENT: a loosening of his limits made by HIM from the portal (HUMAN actor, confirmed, audited, e-mail receipt) does NOT void the LiveAuthorization; a loosening by any other actor stays impossible (class H).

========================================================================
P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX. THE SIGNING GATE, THE ENDPOINT ALLOW-LIST AND THE VAULT BOUNDARY
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.1-4.8 and 6 (hardened 2026-10-16, section 11 there); P4 AMENDMENT 8.

Scope:
- This text REPLACES the placeholder "P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It applies before E0. It binds sections 2, 4.1-4.5, 6, 7.6 and 13; tasks E0-E19; hardening H1-H5 and V; and the AMENDMENT 1, 3 and 4 items named below.
- Order: safe-box tasks SI0-SI5 of that plan land before E7 (SI5 needs E6), SI6 before E8, SI7 and SI8 around E16 (SI8 needs the E16 GO LIVE package). SI9 (the switch-over) comes after E17 and before E19; it does not wait for P17 FN18, which adds sbox's seccomp later.
- Order execution, reconciliation and protective orders become CORE-class code that the self-improvement pipeline changes automatically. The vault, the signers, the authenticated connections, the endpoint allow-list and the ceiling guard form the SAFE BOX, which changes only with his approval.

**1. PROCESS BOUNDARY.** This replaces section 2's "core (uid 1001) is the only process with the vault key and the signer".
- **Where sbox runs.** A new container, trader-sbox, uses the same image with ROLE=sbox, at 172.31.2.2/24 on its own bridge, with memory-high 640 MiB and memory-max 768 MiB (ESTIMATE, measured in SI10), restart-policy on-failure with restart-interval 30 s, and a RouterOS healthcheck. start-trader.rsc starts it first and waits up to 60 s for it to be healthy; core still waits for READY at E13 S0. RouterOS restarts the container when PID 1 exits or memory-max terminates it; the in-container supervisor restarts the sbox process.
- **What only sbox holds.** Its process sbox (uid 1010, nologin) receives the vault key on fd 3 from its supervisor. It is the ONLY process with:
  - the vault;
  - the exchange signers: Binance Ed25519, Bybit RSA-2048 (HMAC fallback), OKX HMAC with passphrase, Kraken HMAC-SHA512;
  - the SMTP app password;
  - the private CA key;
  - the sealed-intake keys;
  - the authenticated private WebSocket sessions and the Binance listenKey.

  It alone sends signed requests.
- **What core holds.** Core (uid 1001) holds NO secret: no fd 3, no TRADER_VAULT_KEY env (the trader-vps entrypoint exits 78 if one is present), no API key id, no listenKey, no signer, no logged-on session, and no import of signing primitives.
- **Where the safe-box code lives.** In package src/trader_safebox, in its own root-owned slot /data/sb/releases/<sv>, hash-checked at start and installed only by the trader-sbox supervisor against an approval token, by the slot protocol of .cache/si-design/PLAN.md 4.13.
- **Files.** /data/vault moves to /data/sb/state (sbox 0700) on trader-sbox's private data mount nvme1/sbox/data (si-design 4.1 SF-P): the SI9 kit mounts the old folder read-only into trader-sbox once, `trader-vault import-legacy` copies and AEAD-verifies it, and the trader-vps copy is retired only after the SI9 acceptance (si-design SI9 V0-V8).
- **The socket.** core reaches sbox only through /run/trader-sbox/sbox.sock:
  - a shared nvme1 folder (mounted read-only in trader-vps, which is not relied on as a boundary); the peer is checked at accept, with per-uid connection quotas, a 64 KiB frame cap and a 1 s frame deadline;
  - peer authentication PA-1 (SO_PEERCRED with identical uid maps, brain P0), or PA-2 (pinned per-peer keys) or PA-3 (TLS with pinned client keys) as the P0 result decides.
- **The peer matrix** is pinned in .cache/si-design/PLAN.md 4.4, as data (peers.toml) and in a frozen test:
  - core 1001: gate.write, gate.replace_stop, gate.read, write.status, stream.attach, authority.register, guard.facts, guard.leverage_bound, ceilings.get, charter.get, step.request, step.lower, step.reset, mail.send, backup.public_key, status; halt and venue.stop only when forwarding his live.stop, emergency.stop or core.sock venue.stop;
  - portal 1002: guard.facts, ceilings.get, charter.get, status, halt, venue.stop, approvals.list, link.open;
  - sictl 1007: guard.facts, ceilings.get, status, mail.send, plus its release verbs and policy.get on sbgk.sock;
  - deploy 1003: ceilings.get, status, halt, venue.stop, plus its release verbs on sbgk.sock;
  - root: halt, venue.stop, status, tls.portal_leaf (the trader-vps supervisor's portal-leaf renewal);
  - sbweb 1012: no verb on sbox.sock; on /run/sbox-local/web.sock only (a private socket in trader-sbox's own filesystem, peer uid 1012 with a pid inside sbox's PID namespace): the human-act verbs, view, halt, venue.stop, si.freeze and release.rollback_parent;
  - anyone else: closed at accept.
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query, a listenKey or a session.
- **Egress.** The exchanges see signed traffic only from 172.31.2.2. The fixed-IP relay's policy route covers that address, and the earlier relay rule for 172.31.0.2 is removed, so no other container leaves from the relay IP. This replaces the MV split-egress addendum's 172.31.0.3.

**2. THE SIGNING GATE.**
- **Requests are structured.** Core builds every write and every signed read as a WriteRequest {venue, segment, endpoint_id, params, client_id, intent_id, envelope}, never as a URL, a query or bytes. sbox builds the canonical bytes from its row schema, signs exactly those and sends them itself. Signed reads are GET-only: gate.read never builds a WRITE row and takes no method from the caller.
- **The write path** keeps this plan's write-ahead order:
  1. tx1 RESERVE (fsync);
  2. tx2 MARK_SENT (fsync), meaning "handed to the signing gate"; the row stores the kernel boot id (tx2_boot_id);
  3. gate.write. sbox runs the allow-list and the guard, writes its journal row (write(2) before the bytes leave; fdatasync every 1 s), signs, and sends on a single-use connection (the pre-opened GENERAL or PROTECT spare when one is ready; each request on its own sender thread).
  - No fsync is added on the fast path, so P10 L-1 stays at exactly 2.
- **Outcomes** (E1 classify_write_outcome):

  | gate.write result | Outcome |
  |---|---|
  | REFUSED(GUARD.*), categorical kind | NOT_SENT with EXCH.GATE_REFUSED and the guard code. Zero bytes sent; never retried. Feeds P4 GUARD_DISAGREE |
  | REFUSED(GUARD.*), race kind | NOT_SENT. Never retried as the same dispatch, except GUARD.RATE: it carries retry_after_ms, and core retries a PROTECT, CLOSE, REDUCE or emergency close once, as attempt+1 under N2/N4, inside protect.verify_deadline_ms |
  | NOT_READY(CLOCK) | NOT_SENT; core re-sends a risk-reducing request at once and re-plans a risk-increasing one |
  | FAULT CONNECT | NOT_SENT |
  | FAULT WRITE or READ | INDETERMINATE |
  | SENT | classified by the venue adapter's write-outcome classifier on status and body |
  | sbox.sock error before the frame was fully written | NOT_SENT |
  | no answer within exec.gate.write_timeout_ms after the frame was written | INDETERMINATE |

  - INDETERMINATE is resolved first by write.status {client_id, tx2_boot_id}: NEVER_SENT means NOT_SENT (answered only when the boot id matches); SENT means classify; UNKNOWN means a venue query by client id (O16/O17). After a host reboot, N7 and S3/S6 stay as written: every SENT row is resolved by venue query, and no NEVER_SENT from before the reboot is acted on.
  - The UNKNOWN horizon is computed conservatively from the tx2 time + recvWindow + the clock bound + the gate timeout. It is tightened by the sign_ts that SENT returns.
- **Signed reads:** gate.read, one call, returning status, rate headers and body; costed by the gate's IP-weight lanes (G18).
- **User streams:** the private streams of all four venues, the Binance user stream included, are opened, authenticated and subscribed by sbox, and core reads their inbound frames through stream.attach. sbox sends no frame other than its own login, subscribe, ping and listenKey keepalive. Core never holds a listenKey.
- **Why sessions stay in sbox (DOC):** an authenticated OKX /ws/v5/private accepts order operations (.cache/mv-design/okx-v5/okx-docs-v5-en.txt:15174-15183); the Bybit auth over "GET/realtime" + expires is the same auth form as the /v5/trade order socket; Binance session.logon makes a session that needs no further signature; a listenKey is a bearer capability for reading his account stream.
- **The ceiling guard:** GR-1 of .cache/si-design/PLAN.md 4.5, as summarised in P4 AMENDMENT 8. Risk-reducing requests are refused only by the allow-list, core's share of the reduce-only rate budget and of the Binance IP weight (CORE_REDUCE; retryable), a cancel of an id already terminal (CANCEL_TERMINAL, zero bytes) or the protection floor. Every leverage write, up or down, is a SETTING admitted only while flat (G15).

**3. ENDPOINT ALLOW-LIST.**
- The authoritative rows live in trader_safebox/data/allowlist/<venue>.json:
  - Binance: exactly 4.4 and 4.5, with marginType ISOLATED only, leverage 1..50, risk-increasing orders LIMIT with a price, MARKET only reduce-only, algo orders reduce-only or closePosition only, and STOP-type algos with workingType MARK_PRICE and priceProtect false;
  - Bybit and OKX: per MV17, MV18 and the mode setup of MV22 (toward one-way or net and isolated, only while flat), with mark triggers required on stop-loss rows;
  - Kraken: per si-design 6.D KRAKEN ROWS (KR-W1..KR-W5, RS-KR; reads GET under /derivatives/api/v3 and /api/history/v3 plus the exact rows POST orders/status and GET /api/auth/v1/api-keys/v3/check). Every Kraken write is refused until KR15 pins them.
  - Signed reads: GET only under the listed prefixes; non-GET reads only as exact READ rows (today Kraken POST orders/status).
- This plan's WRITE_TABLE (E8) and the MV17 and MV18 tables stay as core's request BUILDERS. They are pinned as SUBSETS by tests/security/test_write_path_confinement.py.
- **Refused by name**, in addition to 4.4:
  - every /sapi write; every spot path or category;
  - every transfer, withdraw, convert, sub-account, asset, earn, lending or loan path;
  - Bybit /v5/user/* writes; OKX /api/v5/asset/*, /users/*, /finance/* and close-position;
  - Kraken POST /derivatives/api/v3/withdrawal;
  - batch, cancel-all, mass-cancel and cancel-all-after or countdownCancelAll;
  - priceMatch on entries;
  - positionSide other than BOTH.
- **Transport.** Core's transports keep write_targets = {} on every venue for good. Core sends no signed request and no non-GET request to an exchange host (static rule plus container check C-SB4).

**4. WITHDRAWAL LOCK, LIVE CONSENT, HALT, VENUE SWITCHES.**
- **Withdrawal lock.** sbox polls each key's permissions: Binance GET /sapi/v1/account/apiRestrictions; Bybit /v5/user/query-api; OKX account config; Kraken GET /api/auth/v1/api-keys/v3/check (si-design 6.D G2). It polls every 900 s, and before GO LIVE and any activation; from boot until the first good read, and after a failed read, every 30 s for 2 minutes, then every 60 s until 1,800 s, then 900 s (one cadence, si-design 4.5).
  - A withdrawal, transfer or non-futures write permission SEEN ON any key refuses every risk-increasing write on every venue; NTC.WITHDRAWAL_PERMISSION_DETECTED mirrors it, and reductions pass. The other venues resume on his one tap "the other exchanges are fine" on the safe-box page; the venue that read ON resumes only after a fresh OFF read and his START there.
  - An UNKNOWN state (no successful read for 1,800 s, or an auth refusal or unparsable answer) refuses risk-increasing writes on THAT venue only. It maps to NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v) on that venue (the same code as E13) and clears by itself on the next OFF read.
- **LIVE consent.** The GO LIVE press happens on the safe-box page (tcp/844): the package computed by sbox from its own reads (below), and one press.
  - sbox records the consent with consent_id and ceiling_set_sha256 (the hash of his ceilings and other class-H numbers at that moment), and the active safe-box release sha256 as his approved baseline (recorded, not displayed).
  - His Save on the safe-box page writes ceiling_set and rebinds consent.ceiling_set_sha256 to the new hash in the same sbox.db transaction. The consent stays on, the receipt names the old and new hashes, and per readme :170 there is no new GO LIVE press, whether the Save tightens or loosens.
  - Core mints the lva_ (AMENDMENT 3) from sbox's consent record. The lva_ binds consent_id instead of a limit-set hash frozen at GO LIVE.
  - LiveGate condition (2) is the lva_ plus GuardFacts.live_on. LiveGate condition (3) and P4 D-15(b) become: CeilingView.sha256 == GuardFacts.ceiling_set_sha256 == the consent record's current ceiling_set_sha256. tighter_or_equal is no longer checked against a GO LIVE-time set; core working limits (class W) and guard steps (G17) are excluded from it, because both are bounded by the ceilings.
  - Voiding rules: STOP LIVE, an account or key change, enableWithdrawals or a WITHDRAW event, a DB or audit failure, and the total-loss stop keep their meaning. "A loosening of his limits" now means only a CeilingView whose sha256 differs from the consent record's current hash (an unattested change). A Save he makes on the safe-box page never voids the lva_.
  - The core.sock verb live.go is removed.
- **The GO LIVE package** (E16): the exchange per venue; the masked account; the balance from sbox's reads; risk per trade, maximum exposure and leverage as his ceilings and the current guard steps; the daily loss ceiling and step; the withdrawal permission. Core's recon state is shown as a labelled core fact, and the press is accepted only while core reports recon MATCH. golive_package.py stays core's display copy, with a parity test against sbox's package. The press also requires the policy profile PRODUCTION.
- **STOP LIVE and Emergency Stop.** He can press them on the portal, through core.sock (including the C-15 path `ssh deploy@172.31.0.2 emergency stop`), or from the root shell. Each press does two things at once:
  - it calls live.stop or emergency.stop on core.sock: E16 and 7.7 apply (ENTRY_GATE_CANCEL on LIVE; protection and reduce-only management continue; core keeps running);
  - it calls halt in sbox. HALT is global: G3 refuses risk-increasing writes on every venue, and risk-reducing requests still pass.
  - STOP LIVE voids the lva_ (AMENDMENT 3). HALT and the void lva_ clear together, and only by his GO LIVE press on the safe-box page.
- **Per-venue STOP and Stop all** (readme :161, :174) call venue.stop {v or ALL}, which sets venue_switch STOPPED for that venue or every venue. They never set HALT and never void the lva_ (MV-M23). That venue's open positions stay protected and managed until they close. A STOPPED venue returns only by its START, or START ALL, on the safe-box page; no GO LIVE is needed (readme :161).
- **The other human-only trips of P4 AMENDMENT 4** (ENGINE_FAULT, an unresolved reconciliation, a liquidation, withdrawals enabled, a key or account change, the total-loss stop) are not HALT. They are guard facts (G2, G11) and core trips, cleared by his START or resume on the safe-box page (M4 human_resumes).
- **First connect.** The switch turns ON by itself after a successful first connect (MV22 :1707): sbox's key.activate sets venue_switch STARTED. No START press is needed after a first connect or after GO LIVE.

**5. TASKS TOUCHED.**
- **E0:**
  - contracts AR-SB-01 (trader_safebox imports no trader*), AR-SB-02 (no trader* module imports trader_safebox; the temporary grant TMP-SB-L6 is pinned until SI9) and AR-SB-03 (outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault);
  - test_exec_static gains "no module outside trader_safebox signs or builds a signature, APIKey, Authent or listenKey header";
  - test_no_withdraw_path also scans the union of the gate allow-list.
- **E1:**
  - venue_models.py gains GateEnvelope, built from the P4 AMENDMENT 8 ApprovedOrderIntent fields (origin, reference_symbol, authority_ref and kind, declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256, facts_seq, mark_event_ms, bracket_sha256), plus GateOutcome and GateRefusal;
  - OWN_CLIENT_ID_RE appends the roles gps (guard protect stop), gfl (guard flatten) and gfd (guard funding); client_id() never mints them (classify-only roles);
  - append-only codes: EXCH.GATE_REFUSED, NTC.GATE_DOWN, NTC.SAFEBOX_KEY_MISSING, NTC.GUARD_BACKSTOP, NTC.RELAY_PATH.
- **E2:** plan_dispatch builds the envelope. Risk-increasing plans are LIMIT-priced at worst_entry_price or better. A protective plan never sends a stop looser than the declared stop, and every protective stop uses the VALID_STOP form of .cache/si-design/PLAN.md 4.5 (Binance STOP_MARKET, MARK_PRICE, priceProtect false; Bybit Market, MarkPrice, reduceOnly and closeOnTrigger; OKX slOrdPx -1, mark; Kraken stp, mark, no limit).
- **E3:**
  - recon_model.py gains the ownership class GUARD_BACKSTOP for the roles gps, gfl and gfd; ReadSet gains sbox_sent_cids;
  - D14 does not apply to a gps, gfl or gfd order whose cid is in sbox_sent_cids: a gps order is adopted as the position's protective stop in the protection join (RC-P07 still removes duplicates by id, but keeps the tightest VALID_STOP and never cancels a stop tighter than S*_pos; a looser gps duplicate is removed only by sbox, or left in place as harmless; QR2-09); a gfl or gfd order is adopted as a reduce-only close, and its fills explain D2; all report NTC.GUARD_BACKSTOP, with no DURABILITY_VIOLATION, no EXCHANGE_FAULT input, no HALTED and no N13 sweep;
  - a guard-role cid that sbox reports as NEVER_SENT or UNKNOWN, or that cannot be checked, stays under D14 (fail closed);
  - tests: a gps stop with no core journal row and sbox SENT is adopted with NTC.GUARD_BACKSTOP and no trip; a gfl fill with no core journal row explains the position change; a gps cid that sbox reports NEVER_SENT gives D14;
  - mutations: "gps treated as D14"; "gps exempted without sbox SENT".
- **E4:** dispatch rows gain gate_request_sha256, sign_ts and tx2_boot_id. sbox state never enters core.db.
- **E5:** the EmergencyJournal is unchanged. Emergency mode signs only through the gate. With the gate down it records NTC.GATE_DOWN and exits HALTED; exchange-side stops and the guard's backstops remain.
- **E6:** FakeBinance (and FakeBybit, FakeOKX, FakeKraken) also serve the safe box's loopback suites, including the rehearsal origins of SI28-F.
- **E7:**
  - the production write transport is NOT built in core. Core's write path ends at SignedVenueClient (trader/adapters/base/sbox_client.py) over sbox.sock;
  - signing.py, RequestSigner and HttpRequestSigner (AMENDMENT 4, MV5) leave core's runtime and live in trader_safebox;
  - the stale keep-alive measurement and the CONNECT = NOT_SENT and WRITE/READ = INDETERMINATE rules are implemented in the gate's own client (SI5), with the same tests;
  - the canary-key test applies to sbox.
- **E8:**
  - BinanceTradeFace and BinanceReconReads (and the MV17 and MV18 faces) build WriteRequests and call the gate; signed reads go through gate.read by read_id or path, never naming a WRITE row;
  - trade_transport_settings builds core settings with no write target;
  - license.py and LiveLockOpen stay in core: no write is even requested without them;
  - LG-6 is extended: with phase_gate rows 1..5 only, gate.write is never called.
- **E9:** the Binance user stream and the Bybit, OKX and Kraken private streams all come through stream.attach; core never obtains a listenKey; DELETE stays refused.
- **E10:** SimExchange gains the gate fault switches GATE_REFUSED(kind), GATE_DOWN, NOT_READY(CLOCK) and write.status UNKNOWN, and accepts a price script that drives the four fakes (SI28-F).
- **E11:** dispatch follows section 2. The RateGovernor stays in core, reads the rate headers the gate returns, and sits below the gate's caps (G13 order buckets with core's 50% share; G18's CORE lane at rate.ip_weight_fraction 0.5 and its CORE_REDUCE lane of 300 weight a minute for core's weight-bearing cancels, fapi and dapi counted as one pool). A GUARD.WEIGHT or GUARD.CANCEL_TERMINAL refusal of a cancel is never retried as the same cancel; after a 429 core keeps sending its weight-0 reduce-only placements. A categorical GUARD refusal is never retried; a GUARD.RATE refusal of a PROTECT, CLOSE, REDUCE or emergency close is retried once as above; NOT_READY is retried. The kill-test crash points gain CP-SBX (sbox killed after the send and before the reply).
- **E12:**
  - placement is unchanged, with the VALID_STOP forms of E2;
  - PROTECT, TAKE_PROFIT, TRAIL, REDUCE and CLOSE pass the guard except G1, core's G13 share (retryable) and G14;
  - a move of protection uses gate.replace_stop; a plain cancel of cover passes only when, after it, VALID_STOP cover at or tighter than S*_pos still covers the whole quantity, or a whole-position reduce-only close signed by sbox is in flight, or the position is flat (the protection floor);
  - a looser stop, or a cancel that removes whole cover, is risk-increasing and needs the full Risk chain and authority;
  - settings writes carry a SETTING envelope, with ISOLATED only and modes only toward the required ones while flat; every leverage write, up or down, only while the symbol has no position and no resting order of ours (G15; P5 D6; readme :95), so core never lowers the leverage of an open position;
  - a protective stop move on Binance that gets the U8 uniqueness error is completed by sbox's zero-gap bridge (si-design G14 (6)); a MOVE_NOT_APPLIED answer means a stop at or tighter than S*_pos is already in place, and core may request the move again;
  - the keys protect.working_type and protect.price_protect become frozen mirrors of the safe-box pin (MARK_PRICE and false); they are no longer HUMAN rows, and changing them is a safe-box change.
- **E13:**
  - start step S0 "vault state" becomes "safe-box state": READY, KEY_MISSING, HALT or LIVE_OFF, with UNRESTORED reported PER VENUE in VenueGuardFacts. The box is READY once the vault and clock are ready; UNRESTORED blocks only that venue's risk-increasing requests; signed reads and risk-reducing writes are never held by it;
  - OperatingFacts.withdrawal_permission_detected = the guard fact ON (not UNKNOWN) OR this plan's own poll ON (made through gate.read). When core's own poll fails, it maps to the existing self-clearing NETWORK_DOWN or EXCHANGE_DEGRADED (7.8);
  - NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v) is an entry gate on v that clears by itself;
  - before deciding D14, Recon calls write.status for every gps, gfl or gfd cid that has no journal row and fills ReadSet.sbox_sent_cids;
  - sbox's view differences are reported in recon.report and are rollback trigger S1;
  - permission UNKNOWN uses the one re-read cadence of si-design 4.5 and the one code NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v) (PC2-30).
- **E14:**
  - the gate refuses MARKET risk-increasing orders, so exec.entry.market_as_capped_ioc is fixed true on LIVE and PAPER, so that paper measures what live does;
  - the maximum-slippage cap stays in core;
  - every TWAP slice and every IOC or FOK cap is priced at core's reference ± cap, inside the guard's one-sided band up to band_tol_bps. A G12 PRICE_BAND refusal is a race: NOT_SENT, never retried as the same dispatch; the next slice or a new intent reprices from a fresh reference. Resting GTD and GTX entries after DR-9-V (MV29) are not price-banded by the guard;
  - the AMENDMENT 1 WebSocket-API secondary order path is NOT built in core; it is a later safe-box candidate that needs his approval;
  - connection failover is sbox's spare connection (P10 K7 and OP13 move into the gate).
- **E15 and E18:** unchanged and keyless. PaperVenue never reaches sbox; PAPER uses PaperGuardFacts (P4 AMENDMENT 8 R10).
- **E16:**
  - LiveGate condition (2) also needs GuardFacts.live_on; condition (3) per section 4;
  - the GO LIVE page of the portal becomes a link to the safe-box page; golive_package.py is core's display copy with a parity test against sbox's package;
  - STOP LIVE goes to sbox and to core from any peer (section 4);
  - with sbox down, emergency mode reports, relies on the exchange-side stops and on RouterOS and the supervisor restarting sbox.
- **E17:**
  - limits.set for the keys of P4 AMENDMENT 8 M1 is refused on core.sock with "edit on the safe-box page";
  - risk.resume for HUMAN-only trips leaves core.sock;
  - MV22 verbs after SI9: venue.trading.set {on} and venue.trading.set_all {on}, venue.account.confirm_change, venue.disconnect and every venue.key.* verb are removed from core.sock and from the admin_wire schemas, and their behaviour is served by sbweb. venue.trading.set {off} and venue.trading.set_all {off} stay on core.sock (peers 0, 1002 and 1003, one click): they set core's local OFF at once and send venue.stop {v or ALL} to sbox. venue.close_all, venue.status, venue.recheck and venue.drill.retry stay unchanged. Core keeps no writable ON state: MV E1 and entries_allowed read "switch ON" as GuardFacts.venue_switch == STARTED with no local OFF newer than that record;
  - SMTP sending moves to sbox (mail.send), and P17 notify/smtp.py is retargeted to trader_safebox/mail;
  - the peer matrix adds sbox.sock;
  - new read verb safebox.status;
  - "no plaintext-credential verb" (AMENDMENT 4) stays.
- **E19:**
  - kill tests add sbox: kill -9 before gate.write, during it, and after the send but before the reply;
  - the kill point CP-PWR "host power cut within 1 s after the send": the dispatch ends FILLED by venue query, with no NOT_SENT and no second attempt;
  - live_writes_enabled is measured at the gate's egress spy;
  - new exit key categorical_gate_refusals = 0 in every campaign;
  - container checks C-SB1..C-SB10 (C-SB3 without its seccomp clause until P17 FN18).
- **H1** adds the duplicate-order adversary through gate.write: spare-connection reuse, refused-then-resent, a GUARD.RATE retry racing the original.
- **H2** adds CP-SBX, CP-PWR and write.status UNKNOWN across a boot-id change.
- **H3** adds the gate adversary: envelope mismatch, parameter smuggling, a write smuggled as a read, unicode and encoding tricks, oversize frames, peer spoofing (vps root as uid 1012), mail.send imitating a safe-box e-mail, timing.
- **H4** adds sbox view differences and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders.
- **H5** adds the gate mutations. **V** adds: "no signer, no vault and no listenKey in any core module; core sends no signed or non-GET request to an exchange host".
- **AMENDMENT 4 items moved into the safe box:** the MV9 and MV10 signers, the MV22 sealed intake and key generation, and the venue key permission check. vau_ minting stays in core but requires sbox's VENUE_ACCOUNT baseline and is triggered by sbox's key.activate.

**6. KEYS** (section 13; class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated by evidence"):
- exec.gate.write_timeout_ms 6000;
- exec.gate.read_timeout_ms 6000;
- exec.entry.market_as_capped_ioc is fixed true and no longer adjustable;
- protect.working_type and protect.price_protect become frozen mirrors of the safe-box pin (E12);
- exec.write.spare_per_host and exec.write.spare_max_age_s retire from core (P10 AMENDMENT 3); the gate's constants replace them.
- guard.* values are NOT core configuration; they live in the safe box.

**7. LATENCY.**
- Laptop (2026-10-16, two independent measurements): Ed25519 sign about 30 us p50; RSA-2048 about 0.5 ms; HMAC about 2 us; a guard-like check 12-30 us.
- On the router the gate adds at most 3 ms p99 and 6 ms p99.9 per Ed25519 or HMAC write including the socket hop (signing and checks × 5-6.3; the asyncio Unix-socket hop at 9-15×). Bybit's RSA costs about 3-5 ms wherever it is signed. Both are measured in SI5 and SI10, and P10 OP13 gains a two-process perf mode.
- The brain AMENDMENT 4 target "below 1 ms at p99" applies to core-side local work (lookup, trigger, RiskGate). The gate is part of the P10 K6 (b) router budget of 25 ms frame-to-bytes.

**8. MUST NOT.**
- Never add a verb that returns secret material, a signature, signed bytes or a listenKey.
- Never let core build signed URLs, queries or bodies.
- Never import trader* in trader_safebox.
- Never build a WebSocket order path in core.
- Never add a safe-box dependency without his approval.

**9. UNCHANGED.**
- AMENDMENTS 1-4, except where sections 4 and 5 above move GO LIVE, limits.set, the key verbs, SMTP and the WebSocket API path.
- Idempotency, protection first, the exchange as the source of truth, and no dead-man switch.


========================================================================
P5 AMENDMENT FV 2026-10-23 (the user: every product on Binance, Bybit, OKX and Kraken; source .cache/fv-design/PLAN.md section 9.2)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), copied verbatim by the lead action LA-FV1 on 2026-10-23; decisions: docs/spec/readme-answers.md "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and "2026-10-23 — FV plan accepted with the recommended defaults (Q-FV-1..Q-FV-33)".
**P5 AMENDMENT FV (binds E0, E1, E8, E12, E13, E15).**
- E0's "No withdrawal, transfer, wallet, Spot, Margin or Options code" reads "No withdrawal, transfer or wallet code; Spot, Margin,
  Options, Event and Spread code only in the FV task files with exact grants (FV_WRITE_HOMES)".
- E1: VenueModels carry the family on every order and position (futures only until FV); OWN_CLIENT_ID_RE gains nothing now.
- E13: recon keeps the "unknown wallet movement" alarm; FV22 adds the product ledgers.


========================================================================
P5 AMENDMENT FV 2026-10-23: FUTURES HAND-OFFS H-FV1, H-FV6 (source .cache/fv-design/PLAN.md section 9.1)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.1 "Gaps that affect FUTURES now (found by the FV research and its review; hand to their owners before GO LIVE; LA-FV1)", copied verbatim by the lead action LA-FV1 on 2026-10-23. Owner in this plan: H-FV1: P5-E13 (its P4-H2 and SI6 parts are recorded in .cache/p4-design/PLAN.md and .cache/si-design/PLAN.md); H-FV6: the P5 owner.
- H-FV1 (named owners): Binance TradFi perpetuals pay a dividend "Special" funding (GET /fapi/v1/fundingRate rateType Special;
  income SPECIAL_FUNDING_FEE, DOC BN P6). P4-H2 (arithmetic hardening) makes P4's funding estimate count Special prints as adverse
  funding when published (inside P4's own hardening and verifier, so P4 behaviour changes only there); the SI6 owner makes G6F
  count them; P5-E13 recon classifies the income type. TRADIFI_PERPETUAL is ON at GO LIVE, so this is a futures fix, not FV work.
- H-FV6 (P5 owner): Binance COIN-M stop types move to POST /dapi/v1/algoOrder (-4120 on /dapi/v1/order after a date "announced
  separately", U-BN-10); P5 already plans algoOrder; keep the capability flag.


### E5 engineering clarification — SC9.2 torn tail and immutable archive (2026-10-27)

This implements the existing drop-and-count torn-tail rule and final MERGED step; it is
not a new user decision, a phase acceptance, or a waiver of EX-18/INV-20. ROOT owns this
clarification; the E5 owner must qualify the implementation and integrated review.

- Only the unchanged public verifier's explicitly incomplete, non-durable final tail
  may be replaced. No valid prefix byte, record, hash, order, or parser/kind changes.
- Before touching that tail, preserve the complete original preallocated file in a
  read-only forensic artifact; fsync the file and its owned parent and audit the capture.
  The preserved original bytes are never rewritten. Failure retains the original.
- Verify and merge the actual SQL lineage and audit head before appending the existing
  v1 STATE record with payload state=MERGED. Do not invent another closed kind. The
  marker may replace only that classified incomplete tail after the durable capture.
- Use the real owned inode, private parent, flock, and bounded preallocated space.
  Unknown classification, identity change, copy/audit/space/IO failure means refusal;
  it supplies no outcome, NOT_SENT inference, signing authority, or reopened entry gate.
- Preserve the accepted read-only archive and its evidence. Crash witnesses must cover
  raw capture, audit, marker, publish, and restart/idempotence. Current boot and foreign
  files are never removed. Retention must follow the existing configured policy.

Evidence and original plan: .cache/continuation-20261024/p5-e5-emergency-journal/
archive-v1/plan-reconciliation-v1/; source interpretation: archive-v1/source-proof.json.


========================================================================
E7/SI5 ENGINEERING ABI v1 2026-10-27 — Core keyless gate.write consumer
========================================================================
This engineering clarification implements existing P5 AMENDMENT 5 E7/E8 and
SI 4.4/SI5. It is not a new user decision, authority grant, scope waiver or
acceptance. The original direct-Core E7 experiment is historical UNQUALIFIED;
Core HTTP transport remains GET-only. A3 retains only interim vault custody.

Owners: phase9_ensemble owns the Core SignedVenueClient consumer on PR20;
ROOT owns the independent SI5 producer and its actual peer/interop proofs.
No Core import of trader_safebox, new signer or exchange write is authorized.

The initial RPC supports exactly gate.write. Its canonical JSON outer object
has EXACT fields {"v":1,"verb":"gate.write","payload":<record object>}.
Request payload is the existing public trader_domain.guard_wire.WriteRequest
codec; reply payload is the existing GateOutcome codec. Existing v1 payload
bytes/types stay unchanged. There is no duplicate outer request id. The reply's
inner request_id MUST equal the captured request_id. A boolean version, other
version/verb, duplicate key, missing/unknown field or peer/actor claim in the
outer body is refused. Peer identity comes from the channel, never the body.
Shared synthetic DATA-only golden: tests/fixtures/sbox_gate_write_v1.json;
its ALLOWLIST refusal is not evidence of an authenticated peer or live guard.

A frame has a four-byte big-endian length prefix. Request frame maximum is
64 KiB; each frame must finish within 1 s of its first byte (SI4.4). All caller
budgets are explicit; no timeout/readiness/schema/trading defaults are invented.
The reply cap is REQUIRED from the trusted channel/producer profile. The
initial Core client also refuses any reply allocation above 64 KiB as a
conservative CLIENT allocation guard only; this is not claimed to be SI5's
server/endpoint response cap. Larger reply compatibility remains unqualified.
Missing limits, image-owned peer pin or real profile producer is REFUSED
before I/O. PA1 checks actual SO_PEERCRED against the image-owned pin before
sending any byte. Unsupported PA2/PA3 or unknown context is refused until its
real producer/authentication implementation is independently qualified.

Local channel/protocol/deadline failures are distinct from remote GateOutcome.
After transmitting any RPC byte, oversize/timeout/malformed/mismatched replies
leave local delivery UNKNOWN and require reconciliation by request_id; they
never mint remote REFUSED/FAULT/SENT/NEVER_SENT and never cause a blind retry.
The software phase lock uses actual config.phase_gate.live_lock_open and an
actual passed-phase producer; a missing producer refuses. It is not runtime,
HUMAN, safety-box consent, peer authentication or trading authority. SB guard,
LIVE consent, durable dispatch and the original admission obligations remain.

Source/client/golden tests are bounded engineering evidence only. Actual SI5
producer, PA/P0 deployment context, response-cap interoperability and full
E7/SI5/SI6/phase acceptance remain OPEN until their genuine independent checks.


### E2 dev test-duration budget — explicit user decision (2026-10-28)

User approved «اعتمد ٣ ثوانٍ» after being told this measures the whole development test file, not an order deadline or trading risk. Replace only E2 P-file1 literal whole-pytest dev summary duration strictly below1.5seconds with strictly below3seconds. Keep all current8 tests, dev100 examples, source assertions, seeds/profile/deadlines, financial limits, exchange timeouts and trading protections unchanged. Preserve the original1.5 RED and qualify the existing actual8PASS in2.06seconds against the new criterion without another native run; this alone does not close E2 or Phase5. P-file2's existing at-or-under3seconds and all other acceptance requirements are unchanged.

User also requires reporting a similar acceptance-duration or design-choice blocker needing his decision BEFORE further exploratory native/diagnostic cycles. Reuse unchanged GREEN evidence; new checks require changed/failed/concretely affected scope. Necessary authorized functional repairs and their meaningful focused checks continue.


### E10 funding insolvency: complete synthetic liquidation domain (user 2026-10-28)

User chose «وسّع نموذج التصفية لمعالجتها» when asked whether to refuse an unsupported synthetic funding case before mutation or expand liquidation to handle it. E10 must handle funding-caused insolvency when the supplied synthetic bracket table yields no positive liquidation boundary, without inventing a funding-rate cap.

The normal positive computed liquidation-boundary rule in section8 remains. For this narrow funding-bankruptcy case only, use the injected current observed mark as the synthetic execution price, labelled SYNTHETIC_FUNDING_BANKRUPTCY/UNCALIBRATED; never present it as an exchange-verified execution or invent an insurance credit. Preserve exact funding, realizedPnL and liquidation-commission accounting, including a negative virtual balance/debt. Cancel native working orders/algos and close the position together with funding/income/dedupe/evidence changes atomically; a failed validation or recording step restores the entire pre-operation state, including identities and event projections. No LIVE authority, financial/risk limit or trading timeout changes. Existing valid positive-boundary results remain reusable after exact input qualification; run only genuinely new or affected model cases and the required final finite4 campaign/source acceptance.

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

### P5 owning delivery: CCXT comparison, not a second executor

Attach to the existing venue adapter/reconciliation consumers, coordinated with MV17-22 and KR/FV owners. Build a product-by-operation matrix comparing our native adapter with a pinned CCXT version: instrument identity, Decimal/tick/lot/minimum-notional/contract size, account modes, reduce-only/post-only, order IDs, typed errors, rate budgets and UNKNOWN outcomes. Preserve exchange-specific fields; unified APIs do not prove support.

Initially use public/read-only/offline comparisons. Replacing or invoking a private CCXT transport is not authorized by this plan allocation alone: its key custody/signing must fit the existing SafeBox owner and audited write path before it is enabled. Acceptance includes timeout-after-send/no duplicate order, reconciliation and unchanged risk ceilings. Do not alter active E17/SI9 source or replay unchanged TRAIN evidence for this planning change.

## AMENDMENT HUMMINGBOT-20261108 - selective reference and component reuse

Authority: docs/spec/readme-answers.md "2026-11-08 - Add Hummingbot to selective component integration" and RULES-PRECEDENCE. Supplement EXTERNAL-COMPONENTS-20261107; retain current5/6 priority, leases, one financial/order/risk engine, no-tools brains, native qualification and all acceptance rules. This schedules review/qualified reuse, not a runtime install or accepted implementation. Pin the upstream source/file licenses and transitive dependencies before incorporation (repository Apache-2.0); qualify Python3.14/LinuxARM64, numerical/error/resource behavior and affected gates. Existing independent phase owners implement only evidence-backed gaps. Record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with reasons; no silent omission or forced duplicate architecture. No new LIVE/paid calls, credential import, router deployment, gateway/wallet or general bot runtime.

Existing OMS/reconciliation owners evaluate Hummingbot ClientOrderTracker and connector tests as reference cases: create acknowledgement versus fill, client/exchange IDs, partial/late/duplicate/out-of-order fills, fill-after-cancel, pending cancel, REST/WS disagreement, order-not-found and lost tracking. Add a source/coverage comparison against our original order machine, not a second state machine.

Do not import Hummingbot's lost-order retry/count/expiry policy as proof of exchange absence or safe retry: our UNKNOWN exposure, durable audit, signer authority and reconciliation rules win. Compare shared weighted request pools, precision/contract/fee rules and preserve priority for existing safety operations; an external FIFO throttler cannot replace existing deadline/clock/recovery ownership.

Existing P5 source owners claim any measured-gap repair before editing; reference review is pending, not an assertion that existing code is defective. No replay of accepted gates without a concrete affected input and no new failure fabricated. A bounded evidence-backed reference disposition is the initial delivery; actual changed behavior still requires its normal acceptance. P6/SI9 source remains untouched.

## AMENDMENT AGENT-ENGINE-REFERENCES-20261108 - four selective candidates

Authority: matching readme-answers decision and RULES-PRECEDENCE; supplement external-components/Hummingbot/Jesse allocations to seventeen distinct candidates. These are approved scoped evaluation/qualified reuse tasks, NOT seventeen installed frameworks. Current phase owners and5/6 priority remain; no source lease transfer or completed-check replay. Freeze actual upstream commit, file license/NOTICE and dependency graph, compare measured gaps versus existing components, record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with evidence. Preserve one OMS/financial Store/risk/SafeBox authority and official provider/no-tools/UID boundaries. Qualify Python3.14/LinuxARM64/resources and affected normal gates/review/merge/deployment before actual adoption. No external registration/hosted connection/copy-trading/withdrawal/DEX/new venue/API subscription, paid call, credential import, LIVE or router change is authorized. Marketing, popularity, a successful comparison or an LLM risk opinion is not phase/risk acceptance.

NautilusTrader only: existing OMS/reconciliation owner evaluates selected event/order tests and documentation against our actual state machine: client/venue IDs, acknowledgement/fill order, partial/late/duplicate fills, pending cancel/replace, not-found/UNKNOWN, reconnect and external activity. Record coverage/gap disposition without rewriting a proven component or starting new source work on another owner's lease. Any measured repair uses original OMS/Store/SafeBox and affected acceptance. No external live engine, imported risk authority, Rust rewrite or simulator result overrides exchange reconciliation. Initial comparison does not itself assert a defect or demand repetition of accepted gates. Phase6/SI9 remains untouched.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.


## AMENDMENT P5-H5-CURRENT-CONTRACT-EVIDENCE-20261126

Authority: user2026-11-26 explicitly approved every named role in docs/evidence/phase-5/m5-current-contract-proposal.md (approved-input SHA256 35384086953fd717e62f911ca85ec41741e981a0b69242c59a9d30cdbc6fb1af). This amends ONLY the H5 literal historical killing-id requirement for the50 named UNKNOWN roles: M5-01, M5-02, M5-03, M5-05, M5-06, M5-09, M5-10, M5-11, M5-12, M5-14, M5-15, M5-16, M5-18, M5-19, M5-20, M5-21, M5-22, M5-23, M5-24, M5-25, M5-26, M5-31-E3, M5-34, M5-41, M5-42, M5-43, M5-44, M5-45-E3, M5-46-E3, M5-47-E3, M5-56, M5-57, M5-58, M5-59, M5-61, M5-62, M5-63, M5-68, M5-69, M5-71, M5-72, M5-73, M5-76, M5-77, M5-79, M5-80, M5-82, M5-86, M5-87, M5-90.

For each listed role, accept the separately documented current contract-fault coverage/killing-test evidence mapped to its original plan clause, conditional on actual final exact-source qualification and integrated review. Preserve original UNKNOWN identity, missing-definition history and separate NEW controls; never relabel a NEW fault as a historical kill or assert equivalence/recovered payload. Preserve every known RUN role (including the known other roles of31/45/46/47), all defined mutants, F-01..F-07, H1-H4/new>=25 and real money/position/FULL/recovery/clock/OS/LIVE protections. No source/runtime/gate/deploy success is implied. This user decision replaces the previous method-only acceptance uncertainty for these named roles; current controls still must pass.

## AMENDMENT P5-PROTECTION-VERIFY-10S-20261126

Explicit user2026-11-26: «زيد الثواني الى ١٠». The existing protect.verify_deadline_ms default becomes10000ms from original first fill; this supersedes the earlier5000ms/no-extension decision for this key. The same fixed original absolute deadline, durable FULL/recovery, real position/stop/currentness/freshness/risk/safe-box checks and independent existing deadlines remain. Do not renew any stage timer or change unrelated5s constants. Previous5s RED evidence remains RED; require affected x86/test3 proof and final exact-source gates.

### AMENDMENT SIMPLIFY-P5-CLOSURE-20261127 (user 2026-11-27, «اعتمد الثمانيه كلها»)

The read-only closure-path review of the 18 exit rows and the blockers (51 items, each checked by an independent skeptic) is approved as written: .cache/claude-85437152/p5-simplify-20261127/SIMPLIFY-PROPOSAL-P5.md (sha256 ddd285b1f2fa0ac7...). Verdicts: KEEP 9, MERGE 9, SIMPLIFY 13, DROP 4, DEFER_AFTER_CLOSURE 8, MEASURE_FIRST 8. The user's eight decisions, all with the recommended answer: (1) live_writes_enabled closes on the production-wiring transport spy, gate-egress form to SI9; (2) categorical_gate_refusals closes on the builder conformance and classifier tests, campaign count to SI9; (3) the development-duration target of the property files is dropped (Phase 7 precedent); (4) the final native run is the leg-A subset plus leg B in three serial shards on test3, each under the 6 h cap; (5) the C3/C4 installed-image checks move to the Phase 6 installed role image and must pass before any key entry or LIVE; (6) deploy option B: Phase 5 closes on merge plus native GREEN and the core is installed once with the Phase 6 image; (7) the U13 router measurements move as listed, nothing is written into trader-vps; (8) RISK-LIMITS-USER-20261127 and TOTAL-LOSS-PER-VENUE-HWM-20261127 land right after PR216 merges, without waiting for PR217. Everything that protects money and orders stays (duplicate-order crash matrix and 200 real kills, protection after restart/recovery and power cut, no live writes in PAPER, correct refusals, the native PAPER path). The shortest closure path is the proposal's section 'Shortest closure path': blocker 1 nonflat restart (measure the failing predicate first, repair without relaxing the guard), blocker 2 CP-PWR filled-kill rerun, the recorded outage, the lost-commit test, one focused native packet on test3, then the ONE final train.

## AMENDMENT PAPER-OUTAGE-INCOMPLETE-EXCLUDE-LEARNING-20261127

User2026-11-27 resolves conditional P5S-13 after actual recorded-outage RED130.41s: choose defer catch-up to Phase13 with a durable INCOMPLETE marker on every affected PAPER result. Lab and learning exclude those results from training/evaluation inputs. Phase5 implements/tests quality and exclusion; original historical-stop replay acceptance moves to the existing Phase13 PaperVenue/PaperBroker, not a second engine. No blanket READY refusal, no LIVE protection or money guard waiver. Keep the old RED distinct from the new approved marked-incomplete acceptance.

### ADDENDUM P5S06-LOST-PRIMARY-SI9-AUTO-RECOVERY-20261127 (user 2026-11-27)

After the actual lost-PRIMARY test (DIAG-P5-LOST-PRIMARY-3328115-XB) held new entries but left the filled/no-stop exposure unprotected when every original row was lost, the user explicitly moved that LIVE case from P5S-06 to Phase 6 SI9. GO LIVE must remain disabled in both the start control and its backend until the automatic recovery is implemented and this regression passes. The user specifies a bot-dedicated exchange account: the runtime immediately places exchange-side protection, treats that account's position as its own and rebuilds its durable record from actual exchange data, then protects, reduces or closes it through the ordinary risk limits. It requires no assistant or human recovery step. New entries remain blocked until reconciliation and records are coherent. Preserve the measured RED and regression; this is deferred LIVE acceptance, never a P5 GREEN for that case or permission for LIVE now. The remaining P5 lost-commit cases keep their own actual assertions. This later dedicated-account decision amends the earlier N11 unknown/foreign-position disposition only for this transferred SI9 case; it does not relax current P5 guards.

Deferred witness and exact former P5 fixture context: .cache/integration/p5-to-p6-lost-primary-20261127/MANIFEST.json. Original RED is retained, not acceptance.

### ADDENDUM MAKER-ENTRY-LIVE-20261127 (user 2026-11-27)

U2 is answered for LIVE: AI and rule entries are post-only; immediate entries only for the pump hunter. The rules, protection conditions and owners are in .cache/p10-design/PLAN.md, ADDENDUM MAKER-ENTRY-LIVE-20261127. Nothing is added to the Phase 5 closure path.
