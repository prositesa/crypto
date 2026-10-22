# R11 completion plan (planner: Claude session 4dacd28e, 2026-10-22)

Tree: main fa045d3c, clean. The canonical gate R11-SCOPE-NATIVE-EMPTY-CANONICAL run-0002 was
still running at 15:47 local (run folder has tools.log, empty pytest logs, no summary.json).
This file is a plan. It changes no code and is not an acceptance of anything.

Sources (P4 = .cache/p4-design/PLAN.md; HF = docs/HANDOFF.md; RA = docs/spec/readme-answers.md):
- R11 task text: P4:1111-1160. Path of an intent: P4:255-268. Hand-offs H5-02/03/08/12: P4:1456-1488.
- Amendments that name R11: A3 P4:1560 (replaced by A8 M2, P4:1691); H-1/H-5 P4:1573;
  A5 P4:1602; A6 P4:1611-1613; A8 P4:1653, 1681, 1686-1694, 1732, 1745, 1766, 1773-1778, 1793;
  A9 P4:1809-1820 (R11 part: key read and COLLATERAL rows kept in metrics).
- Laws for every chunk-B engineer: .cache/p4-impl/CHUNK-B-BRIEF.md (gate, mutate.py, no ledger edits).
- Codex's own R11 design (proposal only): .cache/p4-impl/R11/resume-20261019/application-design.md.

## 1. What R11 must deliver, and what already exists (checked in the source, not by a test run)

| Plan item | State at fa045d3c | Evidence |
|---|---|---|
| RiskEngine.dry_run | EXISTS (read-only preview) | src/trader/risk/engine.py:165-167, 173-267; gate R11-DRY-RUN/run-0002 GREEN (HF:1818-1819) |
| RiskEngine.feasibility (RK-64) | EXISTS | engine.py:169-171; gate R11-STAGEA-MINIMUM/run-0001 GREEN (HF:1505-1513) |
| RiskEngine.evaluate (RK-12 lock, audit first, INV-20, reserve) | MISSING | engine.py:3 "not a complete RiskGate", :159 "evaluate/recheck are not delivered" |
| RiskEngine.recheck (RK-13) | MISSING | same; memory_store.py:4-5 "does not implement recheck replacement" |
| Per-book asyncio.Lock | EXISTS, unused by the engine | memory_store.py:1194 (_admissions), 1253-1257 (admission) |
| Atomic audit-first commit unit | EXISTS (records + states + reserve + context + cash hold, one CAS swap) | memory_store.py:170-245 (types), 1316-1376 (commit) |
| L0 ReservationLedger (H-1) | EXISTS, pure | src/trader_domain/risk_reservations.py:565 reserve, 673 mark_dispatched, 683 mark_unknown, 690 apply_fill, 697 confirm_terminal, 704 expire, 752 reservation_views |
| Lifecycle applied to the stored ledger | MISSING (reserve-only) | memory_store.py:660-711 (_reserve_for), docstring :4 |
| Portfolio + metrics() | MISSING (no src/trader/risk/portfolio.py) | grant comment tests/architecture/rules/scope.py:542 |
| PHASE_4_GRANTS: two SCOPE-LATER rows | ONE row (RiskEngine) | scope.py:543-551; test_tripwires.py:63-65 |
| VirtualAccount (EPHEMERAL, starting equity, optional static book) | PARTIAL: flat Binance genesis; reads keep the creation time; no static book | src/trader/risk/virtual_account.py:1-5, 191-198 |
| Paper guard facts (paper_guard_facts over the virtual account) | PARTIAL: one-shot; FINANCIAL_PREDECESSOR_CHANGED after any commit on any book | src/trader/risk/paper_guard.py:1066-1086; tests/unit/ctl/test_native_guard_policy_binding.py:445 |
| Memory sinks report UNRESTORED for durable accounts | EXISTS | memory_store.py:341-345, 1249-1251 |
| CeilingSource / GuardFactsSource protocols | EXIST | src/trader_domain/risk_ports.py:82-118 |
| Book-selected guard/ceiling sources in the engine (A8) | MISSING | no selection code in src/trader/risk |
| RiskCheckRecord ceiling_set_sha256 / guard_facts_sha256 / facts_seq | EXIST at L0 (optional) | src/trader_domain/risk_records.py:417-426 |
| Production collector (RiskInputs for candidate + every book symbol, every venue) | MISSING (only test fakes implement PreviewSource) | engine.py:49-58; tests/unit/risk/test_engine_app.py |
| K8 (every Phase 4 key is read outside trader.config) | MISSING | tests/unit/config/test_risk_keys.py:1 |
| Tests RK-T06, audit spy, both audit-failure rules, stale, recheck triggers, lifecycle | MISSING | grep of tests/unit/risk |
| Six R11 mutations | NOT RUN (no .cache/p4-impl/R11/mutations.json) | P4:1154-1160 |

Codes the work needs already exist: SYS.AUDIT_WRITE_FAILED, SYS.CLASS_VIOLATION,
RISK.STATE_NOT_RESTORED, RISK.DUPLICATE_INTENT, RISK.STALE_INTENT, RISK.NO_BRAIN_AUTHORITY,
NTC.LIVE_NOT_AUTHORIZED (src/trader_domain/risk_codes.py:81-143). No new reason code is needed.

## 2. Scope ruling: what is R11 and what is not

R11 is the thin application layer of P4:1111-1160 plus the R11 lines of the amendments listed
above. The items below were carried under the "SAME R11" label (HF:442, 933, 1861) but no plan
line gives them to R11. They move to their owners (section 5) and are NOT part of this plan:

| Item Codex listed as open | Owner by the plans | Why not R11 |
|---|---|---|
| "effective18P" / the 69-row temporal compiler (38T+4A+18P+9K, HF:3442-3443) | none; candidate for P4-H1/H3 if wanted | No P4 line asks for it. R11 needs inputs "with their ages" (P4:1124, 262); L0 already checks ages (risk_book.py:417-420, risk_evaluate.py:1010) |
| native current FeeSource | P5 H5-09 (signed reads incl. commissionRate, P4:1480-1482) | PAPER/SIM use the configured paper fees (P4:1334, paper_config.py:1694) |
| non-flat account evolution (fills, fees, funding, settlement) | P5 paper/sim adapters, P13 paper ledger | P4:1141 asks only for starting equity plus an optional static book |
| durable store, owned orders, protection | P5 (H5-03 rebuild, H5-07, H5-08) | P4:1143 "the durable store is Phase 5" |
| Linux vault, entry migration | L6/L7 (SI3) | not Phase 4 |
| e-mail delivery, off-router heartbeat | P17 / SI7 (RA:512-526) | R11 sends nothing |
| ENTRY/admission authority for real orders | P5 (D-15, H5-10) | R11 returns ApprovedOrderIntent only (P4:1128) |

DECISION D1 (recommended default: accept). Close R11 at the plan text. The user's standing rule
"take the recommended defaults" is recorded at P4:1811; he may object.

## 3. Rules for every sub-task (in addition to AGENTS.md and CHUNK-B-BRIEF.md)

- One engineer at a time on the same checkout (main). Claim the sub-task on the HF work board row
  "P4 chunk B" before code, commit, sync (AGENTS.md section 1.3). Never edit tracked files while a
  gate runs.
- Acceptance gate for each sub-task: `C:/Python314/python.exe -I scripts/linux_gate.py gate
  --label P4-R11-Cn` (the last one uses `--label P4-R11`). "Green and ledger-exact" means:
  summary.json verdict GREEN; per leg exactly the known 5 failures, 3 collection errors and 115
  skips, and the 6 known mypy diagnostics in 4 entries (example: HF:1872); scripts/linux_ledger.json
  unchanged. A run with no summary.json has NO verdict. A RED run is kept, never relabelled.
- Last accepted whole gate: pytest-A 3,017 s, pytest-B 3,024 s (R11-RECORDED-COHORT-CANONICAL
  run-0001 summary.json:39, 50). Iterate with `linux_gate.py pytest --leg B -- tests/unit/risk -q`
  and `linux_gate.py tool`, then ONE whole gate.
- Mutations: `.cache/p4-impl/mutate.py` with `.cache/p4-impl/R11/mutations.json`
  (format in mutate.py:5-8). Each listed mutation must be killed; a survivor means stronger tests.
- trader.risk imports trader_domain only (tests/architecture/rules/contracts.py:64-68, 262-273).
  No host clock, uuid, random, numpy, socket or env (test_risk_static). Time comes from the owned
  exchange-corrected clock (memory_store.py:1434-1508).
- The phase keeps exactly three property files (P4:1786). Do not add a property file.
- The risk modules check exact types and their own identities (paper_guard.py:979-1016). Prefer
  additive changes. Avoid new _Root fields (every _Root constructor would change: memory_store.py:1181-1193
  and the install helpers). Keep every existing anti-forgery test meaning; when the plan forces a
  behaviour change, replace the assertion with one of equal strength and say why in HF.
- A risk-reducing intent is never blocked by market data, limits, guard, latch, audit failure or
  the entry lock (P4:268, 1127; GLOSSARY INV-20 at docs/GLOSSARY.md:363).
- No change to L0 decision arithmetic accepted in R8-R10 (risk_evaluate.py, risk_verify.py,
  risk_ceilings.py formulas), no limit value, no ledger edit, no Phase 1-3 behaviour change, no
  trader_safebox import, no order/cancel/leverage/margin code, no router, network, account or model.

## 4. Sub-tasks (in order)

### R11-C1 Settle the canonical gate that is already running
- Goal: a verdict for main fa045d3c (scanner change; file SHA256 prefixes scope.py 55a36c95,
  test_scope_rule.py 18419c95, HF:146-151) before any R11 code.
- Files: none changed, except an HF "Now" entry and the board row.
- Public names: none.
- Behaviour: wait for .cache/linux-gate/R11-SCOPE-NATIVE-EMPTY-CANONICAL/run-0002/summary.json.
  GREEN and ledger-exact: record acceptance of the scanner change. RED: keep the run, fix only the
  named cause in the two scanner files, rerun the same label. No summary (Docker stopped again, as
  in run-0001, HF:136-144): no verdict; start Docker Desktop and rerun the same label.
- Tests: none new. The 24,712 per leg in HF:158 is a forecast, not acceptance.
- Acceptance: R11-SCOPE-NATIVE-EMPTY-CANONICAL run-000n green and ledger-exact.
- Must NOT: start C2 while the gate runs; touch any tracked file during the run; count the focused
  831/1 or ORACLE1 results as a whole-gate pass.

### R11-C2 Reservation lifecycle on the stored ledger (P4:1133-1137, H5-03 P4:1460-1462)
- Goal: the memory repository applies dispatch, fill, UNKNOWN, terminal and expiry to the stored
  ledger, and can withdraw an undispatched reservation (needed by recheck, C8).
- Files:
  - src/trader_domain/risk_reservations.py (L0, additive, H-1 P4:1573): `withdraw`.
  - src/trader/risk/reservations.py: the lifecycle event types (the plan's ledger shell, P4:1114).
  - src/trader/risk/memory_store.py: two public methods; docstring lines 1-11 updated to what is true.
  - tests/unit/risk/test_reservations.py, tests/unit/risk/test_memory_store.py (extend).
- Public names:
  - `withdraw(ledger, reservation_id, now_utc_ns) -> ReservationTransition`: only a RESERVED item;
    reuse the existing expiry tombstone (expired_at_ns), so no new ReservationPhase member.
  - reservations.py: frozen `Dispatch`, `Fill`, `Unknown`, `Terminal`, `Withdraw` and
    `LifecycleEvent` (their union); each maps 1:1 to the L0 call at risk_reservations.py:673-704.
  - `MemoryRiskRepository.apply_lifecycle(book, expected: AdmissionStamp, event) -> LifecycleApplied | Stale`
  - `MemoryRiskRepository.expire_due(book, now_utc_ns) -> LifecycleApplied | None` (None = nothing due).
- Behaviour: CAS publication like commit (memory_store.py:1316-1376); book revision +1; audit head
  unchanged (lifecycle audit rows belong to P5's risk_reservation table, H5-08). A DISPATCHED or
  UNKNOWN reservation never expires; a terminal with zero fill releases; UNKNOWN keeps the whole
  amount; duplicates are idempotent; conflicts stay faults and keep blocks_new_increases true
  (risk_reservations.py:12-16; engine.py:224).
- Tests: reserve then dispatch, partial fill, terminal (retained = filled); reserve then terminal
  unfilled (projection drops it); reserve then UNKNOWN past valid_until (whole amount kept);
  expire_due at valid_until - 1 ns (kept) and at valid_until (expired); withdraw RESERVED (ok) and
  DISPATCHED (refused); Stale when the stamp moved; dispatched reservation still blocks new increases.
- Acceptance: gate P4-R11-C2 green and ledger-exact.
- Must NOT: write any dispatch caller (P5); add audit records for lifecycle; change the reserve-only
  check of commit or blocks_new_increases; add a _Root field.

### R11-C3 An ephemeral virtual book that keeps working after its first decision
- Goal: SIMULATION and PAPER VirtualAccounts that read fresh, carry the optional static book of
  P4:1141, and give guard facts re-derived from the current virtual state after every commit
  (P4:1653, 1766, 1774: "paper_guard_facts otherwise").
- Why: account() returns the genesis account with its creation time (virtual_account.py:191-198),
  and VENUE sizing refuses an account older than recon.account_max_age_ms (risk_book.py:417-420);
  the paper guard is valid only at its activation anchor (paper_guard.py:1066-1086), so with the
  shared audit head a second increase on any book cannot commit. RK-T06 (C7) needs both fixed.
- Files:
  - src/trader_domain/virtual_account.py (L0 VirtualAccount transitions, H-1): optional static book
    and two pure projections.
  - src/trader/risk/virtual_account.py, src/trader/risk/paper_guard.py.
  - src/trader/admin/ctl/virtual_account.py only if a constructor signature changes.
  - tests/unit/risk/test_virtual_account.py, test_paper_guard_source.py,
    tests/unit/ctl/test_native_guard_policy_binding.py.
- Public names:
  - `VirtualAccountConfig.static_positions` (optional, default empty).
  - `virtual_account_state(genesis, static_positions, now_utc_ns) -> AccountState`.
  - `paper_account_of(genesis, static_positions, ledger) -> PaperAccount` (live reservations become
    pending_entries, as GR-1 requires for the open count and gap headroom, P4:1653).
- Behaviour:
  - account(book, venue) stamps the read with the owned clock's current exchange-corrected time;
    if that clock is unusable it returns None (unknown; entries close). DECISION D3 (default: yes):
    the ephemeral account is its own truth, so its read is current and reconciled.
  - PaperGuardOwner derives facts on every read with the existing L0 paper_guard_snapshot
    (risk_ceilings.py:1010) over paper_account_of(current root). The commit check compares the
    context's guard snapshot with the one derived from the root being replaced. Keep CONFIG_CLOSED,
    CONFIG_UNAVAILABLE and every identity fence. With no sbox facts the canary is inactive and the
    note reads "guard facts: PAPER (sbox unavailable)" (P4:1766).
  - Empty static book: genesis bytes, hashes and receipts unchanged (old graph preserved).
  - LIVE stays refused (virtual_account.py:168); durable stays False.
- Tests: two and then five sequential commits on SIMULATION all bind; after each commit the open
  count includes the new pending entry and the gap headroom shrinks; facts from another root are
  refused; account as_of equals the owned clock; unusable clock gives None; static book appears in
  the account and in book exposures. The assertion at test_native_guard_policy_binding.py:445
  (FINANCIAL_PREDECESSOR_CHANGED) is replaced by "facts not derived from the current root are
  refused", which keeps its anti-forgery purpose; record the reason in HF.
- Acceptance: gate P4-R11-C3 green and ledger-exact.
- Must NOT: model fills, fees, funding or settlement (P5/P13); read any live GuardFacts field but
  the canary on a non-LIVE book (V, P4:1793); change paper_guard_snapshot formulas (R10); add a
  GuardSource member.

### R11-C4 Book-selected guard and ceiling sources, and the limit set (A8, A6, M1, M2)
- Goal: the R11 lines of A8 (P4:1773-1777): CeilingSource and GuardFactsSource chosen by book;
  limit set = guard ceilings and his class-H numbers + core working limits + guard steps; working
  value above its ceiling refused at load (A6, P4:1611).
- Files: src/trader/risk/inputs.py; tests/unit/risk/test_engine_app.py; tests/unit/risk/fakes.py
  (a static guard double).
- Public names:
  - `GuardSelection` (frozen): ceiling, guard, origin, leverage bound, note.
  - `select_guard(book, *, live_ceilings, live_facts, virtual_guard, now_utc_ns, max_age_ns) -> GuardSelection`.
  - `assemble_limits(book, offline: RiskLimitSet, selection: GuardSelection, state: RiskState | None) -> RiskLimitSet | RiskCode`.
  - `AuthoritySource` Protocol: `registered_authorities() -> Mapping[str, RegisteredAuthority]`.
  - tests/unit/risk/fakes.py: `StaticGuard` (CeilingSource + GuardFactsSource over the existing
    builders tests/unit/risk/state_support.py:53 and test_ceilings.py:70).
- Behaviour:
  - LIVE: only the injected live sources (sbox_client later, SI9). GuardUnavailable, facts older than
    risk.guard.facts_max_age_ms, or CeilingView.sha256 != GuardFacts.ceiling_set_sha256 give no
    facts, so L0 answers NTC.GUARD_UNAVAILABLE (risk_evaluate.py:1296-1298). The M1 keys
    (P4:1686-1688) come from CeilingView; the core offline copy is never used on LIVE (V, P4:1793).
  - Non-LIVE: the book's own virtual guard (C3) and the offline copy (P4:1689).
  - Working values taken from RiskState above their ceiling: refuse with SYS.CLASS_VIOLATION.
  - entry_cap_bps comes from CeilingView.max_slippage_bps (live or offline view; P4:1732;
    risk_evaluate.py:1747). Do not register exec.entry.* keys (P5 owns them).
  - Registered authorities (M2, P4:1691): LIVE from GuardFacts; non-LIVE from an injected
    AuthoritySource feeding the virtual guard. DECISION D7 (default): none is injected until the
    brain journal exists, so AI-origin entries on PAPER/SIM are refused RISK.NO_BRAIN_AUTHORITY;
    MANUAL origin is unaffected (risk_intent.py:147-155).
  - The fixture-based StaticGuard is a stand-in. DECISION D2 (default: yes): R11 tests use it until
    SI6 delivers the frozen tests/invariants/fakes/fake_guard.py (SI:1944), then SI6 swaps it in.
- Tests: LIVE with missing, stale, sha-mismatched, unrestored or stale-flagged facts gives no open
  guard (H3, P4:1791); PAPER/SIM never call the live sources except for the canary; LIVE limit set
  equals the CeilingView values for the M1 keys whatever the offline copy holds; working above
  ceiling gives CLASS_VIOLATION at the exact boundary (equal passes, one step above fails); via
  dry_run with the test PreviewSource fake (test_engine_app.py:61-95) an AI-origin PAPER entry with
  no registered authority is REJECTED NO_BRAIN_AUTHORITY; a reduction never calls select_guard.
- Acceptance: gate P4-R11-C4 green and ledger-exact.
- Must NOT: build sbox_client or FakeGuard's frozen file (SI6/SI9); import trader_safebox; read a
  ceiling value from core config on LIVE; add a property file (use boundary tests).

### R11-C5 The production collector (candidate and every book symbol, every connected venue)
- Goal: P4:1124 and A5 P4:1602: one collector gathers RiskInputs, limits, policy, Stage A and guard
  facts for the candidate AND every symbol of the book (positions, working entries, reservations),
  with original source times, from every connected venue.
- Files: src/trader/risk/inputs.py (collector and pure port projections); tests/unit/risk/test_engine_app.py.
- Public names:
  - `VenueSources` (frozen): the L0 ports of one venue (AccountReader, InstrumentSource,
    BracketReader, FeeSource, CandleReader, DepthSource, SessionCalendar; risk_ports.py:122-205).
  - `PolicyTerms` (frozen): the settings-derived numbers EvaluationPolicy needs
    (risk_evaluate.py:287-322).
  - `RiskCollector` implementing PreviewSource (engine.py:49-58):
    `async collect(intent, expected) -> PreviewPacket` and
    `async collect_book(book, expected) -> tuple[RiskInputs, BookTerms]` (for Portfolio, C9).
  - Pure projections from the owned sources into those ports: OwnedMarketController
    (market_source.py:319-323), PaperConfigurationOwner.fee_rates (paper_config.py:1694),
    VirtualAccount (C3).
- Behaviour:
  - Iterate a mapping VenueId -> VenueSources (only Binance connected today). A venue with no fresh
    account contributes per rule MV-0 through the existing L0 sizing (risk_book.py:417-465); never
    synthesize a zero account. With Binance alone the result must equal today's (MV:1406).
  - reservations = reservation_views of the stored ledger (the engine checks equality, engine.py:221-226).
  - Stage A through the existing producer (BinanceMarketSource.collect_stage_a,
    src/trader/admin/ctl/market_source.py:364, injected as a callable), kept as NativeStageA.
  - Guard and limits through C4. reference_equity (F-R7-3, HF:5336-5337): the virtual starting
    equity for ephemeral books; the stored RiskState reference otherwise.
  - live_authorization from an injected optional source; None makes LIVE refuse NTC.LIVE_NOT_AUTHORIZED
    (D-15; producer is P5 H5-10).
  - now_utc_ns pinned once from the owned clock after the awaited reads; source times never
    restamped; host time never used.
- Tests: candidate plus held symbols all present; a held symbol with missing facts makes the entry
  REJECTED (not silently dropped); a stale second venue (a Bybit fake) contributes 0 to equity;
  Binance-only answer equals the existing dry_run answer on the same fixtures; RiskEngine.dry_run
  with RiskCollector end to end on SIMULATION.
- Acceptance: gate P4-R11-C5 green and ledger-exact.
- Must NOT: build VenueRegistry (MV21) or the AGGREGATE layer (MV14); add network reads; change
  admin/ctl/market_source.py behaviour (Phase 3 rule, CHUNK-B-BRIEF.md:33-34); invent a fee time.

### R11-C6 Composition root and K8 (every Phase 4 key is read)
- Goal: one production wiring of RiskEngine + RiskCollector from settings, and K8 (P4:1119, 476).
- Files: src/trader/admin/ctl/virtual_account.py (existing R11 composition: build_virtual_account_runtime,
  line 2593); tests/unit/config/test_risk_keys.py (add K8); tests/unit/ctl/ (wiring test).
- Public names: `build_risk_engine(settings, runtime, ...) -> RiskEngine`;
  `policy_terms_from_settings(settings) -> PolicyTerms`.
- Behaviour: read every Phase 4 key that a decision uses (exec.risk.max_verdict_age_ms,
  exec.intent.ttl_s, risk.guard.*, data.max_age_ms.*, recon.account_max_age_ms, paper.*,
  risk.inv.*, risk.limits.* through RiskLimitSet.from_values, risk_limits.py:316). The release
  identity for stored contexts is computed here and injected. DECISION D8 (default): sha256 over
  the sorted source bytes of trader_domain/risk_*.py and trader/risk/*.py.
- K8 rule: for each of the 114 Phase 4 keys (test_risk_keys.py:241-246) a production module
  outside src/trader/config references its key constant or its exact name, or the key is a field
  that RiskLimitSet.from_values consumes by exact name. A key only defaulted is not read.
  Planner's read-only grep: 44 of the 99 names I extracted have no exact literal outside config
  (many may be read through RiskLimitSet field names). The engineer computes the real unread set
  first and wires each one.
- Tests: K8; a wiring test that builds the engine from the default settings and dry-runs one
  SIMULATION entry; changing one key changes the policy hash.
- Acceptance: gate P4-R11-C6 green and ledger-exact.
- Must NOT: create R12's files (admin/ctl/risk.py, risk_wiring.py, risk_render.py, P4:1166); add a
  ctl command; change a default value or a key class.

### R11-C7 RiskEngine.evaluate with both audit-failure rules (P4:1121-1128, INV-20)
- Goal: the executable RiskGate path: per-book lock, collect, L0 evaluate, independent verify,
  RiskCheckRecord written BEFORE return, reservation on approval.
- Files: src/trader/risk/engine.py; src/trader/risk/memory_store.py (one keyword-only seam);
  tests/unit/risk/test_engine_app.py; tests/unit/risk/fakes.py; .cache/p4-impl/R11/mutations.json.
- Public names:
  - `RiskEngine.__init__(repository, source, *, reservation_ids, journal, release_sha256, engine_version)`.
  - `async RiskEngine.evaluate(intent) -> GateAnswer`; `RiskEngine.audit_failures -> int`.
  - `ReservationIds` Protocol `next_id(intent, stamp) -> str`; default `DerivedReservationIds`
    (deterministic from book, intent id and stamp; no uuid or random, test_risk_static).
  - `EmergencyJournal` Protocol `append(failure: AuditFailure) -> None`; `MemoryEmergencyJournal`
    labelled "Phase 4 memory sink; the durable store is Phase 5" (P4:1143; GLOSSARY:504).
  - `MemoryRiskRepository(..., audit_tap: AuditSink | None = None)`: called with each record of a
    unit, in order, inside the publication section after the CAS check and before the swap;
    AuditWriteError aborts the swap and propagates.
- Behaviour (follow the working recipe in tests/unit/risk/test_memory_store.py:112-152):
  1. Exact TradeIntent. Same intent id and bytes already committed: return the original answer
     (repository.lookup, memory_store.py:1279); same id, other bytes: REJECTED RISK.DUPLICATE_INTENT,
     nothing new committed.
  2. Reduction: no lock and no entry facts; L0 evaluate as engine.py:210-213; commit the check
     record without reservation. If the commit fails: return the reducing verdict anyway, append an
     AuditFailure to the journal and count it ("raised and counted"). DECISION D9 (default: yes).
  3. Increase: `async with repository.admission(book)`; expire_due (C2); stamp; collect (the SAME
     collector as dry_run); state from the repository (a durable UNRESTORED state gives
     RISK.STATE_NOT_RESTORED in L0); allocate the reservation id only now; L0 evaluate with
     dry_run False; verify_approval (risk_verify.py:2259) on an approval, failure gives REJECTED
     CALC_FAILURE with no payload; DecisionContextV2.capture (risk_replay.py:680) with the record
     coordinates; reservation_spec_from_context (reservations.py:48); reserve; PreparedDecision; commit.
  4. Results: Committed -> its answer. Stale -> recollect and re-evaluate under the same lock, at
     most a code constant of attempts documented as an engineering bound (precedent
     risk_reservations.py:41-42); exhaustion gives REJECTED CALC_FAILURE. CashBudgetRejected ->
     commit an audited REJECTED verdict (memory_store.py:228-245). AuditWriteError -> REJECTED
     SYS.AUDIT_WRITE_FAILED, approval None, no reservation.
  5. Every verdict, approved or rejected, has its record committed before evaluate returns. The
     committed record carries ceiling_set_sha256, guard_facts_sha256 and facts_seq when facts exist.
- Tests:
  - RK-T06 (P4:1146): SIMULATION; 20 entries, each APPROVED alone, that jointly exceed one cap;
    asyncio.gather; an independent Fraction oracle over the committed ledger shows no cap breached;
    under the lock every decision commits on its first attempt (a commit-attempt spy).
  - dry_run equals evaluate on the same snapshot (economic fields equal; dry_run flag, reservation
    id and the hashes that contain them excepted) and leaves no trace (root object unchanged,
    reservation_ids spy not called, journal empty) (P4:1147).
  - duplicate id; stale intent (older than exec.intent.ttl_s gives STALE_INTENT, audited) (P4:1148).
  - audit order with the tap spy: the RiskCheckRecord reaches the tap before evaluate returns, and
    after return the audit head equals its hash (P4:1149).
  - both audit-failure rules with the tap raising AuditWriteError (P4:1149).
  - UNRESTORED on a durable fake: LIVE book with a durable UNRESTORED state: increase REJECTED
    RISK.STATE_NOT_RESTORED, reduction APPROVED (P4:1151).
  - a reduction completes while the entry depth source is stalled and the guard raises.
- Mutations (mutations.json): M07 reservations not counted; the lock removed (killed by the
  first-attempt spy, because the CAS alone prevents a breach); the audit written after return;
  dry_run reserves; UNRESTORED treated as fresh. Each mutation edits R11's own code.
- Acceptance: gate P4-R11-C7 green and ledger-exact; the five mutations killed.
- Must NOT: change L0 evaluate/verify arithmetic; let dry_run allocate, commit or expire; hold the
  lock for reductions; return an approval that is not committed; send or dispatch anything.

### R11-C8 RiskEngine.recheck (RK-13, H5-02, A8 P4:1776)
- Goal: re-evaluate before dispatch when the verdict aged out or a governing input changed.
- Files: src/trader/risk/engine.py; src/trader/risk/memory_store.py (recheck request key and an
  atomic withdraw-plus-reserve unit); tests/unit/risk/test_engine_app.py; mutations.json.
- Public names: `async RiskEngine.recheck(intent, prior: GateAnswer) -> GateAnswer` (the RiskGate
  signature, risk_ports.py:383); `RecheckRequest(intent, prior_record_hash)`;
  `PreparedDecision.superseded_reservation_id: str | None = None` (new last field with a default).
- Behaviour:
  - prior must be this intent's committed answer; otherwise REJECTED CALC_FAILURE.
  - Triggers: now >= valid_until; limit-set hash changed; kill/trip state of the scope changed; the
    intent symbol's position changed (P4:1130); ceiling_set_sha256 or guard steps changed (P4:1776);
    the instrument's state changed (P5:733 "symbol state"; DECISION D4, default: include).
  - No trigger: return prior unchanged; no record, no ledger change.
  - A trigger: under the book lock, collect a view that excludes exactly the prior's own
    undispatched reservation, evaluate fresh, commit one unit that withdraws the prior reservation
    (C2) and reserves the new one if approved. The approved quantity is the remainder P5 slices
    against (P5:1521).
  - A prior whose reservation is DISPATCHED or UNKNOWN: refuse with a clear reason. Per-slice
    recheck after partial dispatch is P5's design (DECISION D10, default); blocks_new_increases
    stays.
- Tests: each trigger alone (valid_until at == and at -1 ns); no trigger returns the identical
  prior and the same ledger; replacement leaves exactly one live reservation for the intent;
  a fresh rejection withdraws the prior reservation; retry of the same recheck is idempotent;
  dispatched prior refused.
- Mutation: recheck ignores a limit change.
- Acceptance: gate P4-R11-C8 green and ledger-exact; the mutation killed.
- Must NOT: reuse a prior across a trigger; release a dispatched or UNKNOWN reservation; renew a
  TTL on a duplicate (memory_store.py:198-200).

### R11-C9 Portfolio, the second grant, all six mutations and R11 acceptance
- Goal: Portfolio.metrics() (P4:1139; H5-12 P4:1488), the second SCOPE-LATER grant (P4:1115-1117),
  the R11 mutation list re-run together, and the R11 gate.
- Files: NEW src/trader/risk/portfolio.py; tests/architecture/rules/scope.py (append the row,
  update the comment at line 542); tests/architecture/test_tripwires.py (PHASE_4_LATER_ROWS, line
  63-65); tests/unit/risk/test_engine_app.py; .cache/p4-impl/R11/mutations.json; docs/HANDOFF.md.
- Public names: `class Portfolio` with `__init__(repository, collector)` and
  `async metrics(book, scope: RiskScope) -> BookMetrics`; Grant("src/trader/risk/portfolio.py",
  "SCOPE-LATER", "class Portfolio", "ARCHITECTURE AR-P-04", reason).
- Behaviour: collect_book (C5) -> book_exposures -> equity_for_sizing -> book_metrics
  (risk_book.py:920, 490, 1116). Read-only. COLLATERAL rows stay in the metrics (A9, P4:1812).
- Tests: metrics equal L0 book_metrics on the same inputs; per-venue scope; static book (C3)
  appears; no repository change; the grant pin tests (test_tripwires.py:279-297) pass with
  exactly two rows.
- Mutations: run all six of P4:1155-1160 together with mutate.py; each killed.
- Acceptance: gate P4-R11 green and ledger-exact; mutation table complete; HF "Now" and board
  updated (R11 DONE; next MV14, which sits between R11 and R12, P4:1603); user decisions D1-D10
  recorded in RA in the same commit if he gave any.
- Must NOT: add any other grant (V expects exactly two restricted rows, P4:1442-1446); build the
  AiRiskView tool (Phase 6, HA-01) or the dashboard (P17).

## 5. Hand-offs (not R11; listed so nothing is lost)

| To | What |
|---|---|
| MV14 (next after R11, P4:1603) | AGGREGATE layer, one-bet rule, scoped trips, binding_scope, NavLedger flows. Note: MV14's escalation and contagion keys (MV:1378-1379) are cancelled by A7 (P4:1621) |
| R12 | ctl risk commands and files (P4:1163-1168); limits from the mirror with an OFFLINE fixture (P4:1779-1783) |
| R13, R14 | leverage ceiling from the mirror (P4:1784); GUARD-FENCE P9 in property file 2 (P4:1786) |
| P4-H1..H4, V | concurrency/replay attacks (P4:1394, 1400-1401); H4 re-applies every mutation list (P4:1433); V checks P4:1442-1446, 1793 |
| chunk-B residual before H1 (DECISION D5) | H-5 authority half: AuthorityKind LAB_ASSUMED_ARMED and authority_admissible (P4:1573; P12:580); only the liquidity half exists (risk_inputs.py:1517) |
| P5 | dispatch caller of the lifecycle (E8), lifecycle audit rows and durable RiskStore/AuditSink (H5-08), restart rebuild (H5-03), reconciled AccountReader (H5-04), LiveAuthorization (H5-10), native fees (H5-09), durable EmergencyJournal (SECURITY 9.2), per-slice recheck after partial dispatch, dispatched-reservation guard coverage |
| SI6 / SI9 | frozen FakeGuard (SI:1944); production sbox_client (P4:1652) |
| MV21 | the real VenueRegistry and per-(venue, symbol) locks (MV:1632-1645) |
| Lead (DECISION D6) | the Kraken P4 amendment exists only at .cache/kr-design/PLAN.md:2222-2282 and was never appended; its number 9 collides with P4 AMENDMENT 9 (P4:1809). Append it under a new number before KR work |
| Brain phases | the producer of registered authorities for non-LIVE books (D7) |
| P17 / SI7 | mandatory e-mail delivery and the off-router heartbeat (RA:512-526) |
| Learning (LE) | class W working-limit writer; R11 only reads RiskState.working |

## 6. Decisions (each has a recommended default; under the standing rule at P4:1811 the default applies unless the user objects)

| Id | Question | Default |
|---|---|---|
| D1 | Close R11 at the plan text and move Codex's extra items to their owners (section 2) | yes |
| D2 | R11 tests use a test-local StaticGuard until SI6's frozen FakeGuard exists | yes |
| D3 | An ephemeral account read is stamped with the owned clock's current time | yes |
| D4 | Recheck also fires on a change of the instrument's state (P5:733) | yes |
| D5 | The H-5 authority half is a separate chunk-B task before P4-H1 | yes |
| D6 | The lead appends the Kraken P4 amendment under a new number | yes |
| D7 | Non-LIVE registered authorities come from an injected source, empty until the brain journal exists | yes |
| D8 | Release identity = sha256 of the sorted risk source bytes, computed in the composition root | yes |
| D9 | "Raised and counted" for a reduction = EmergencyJournal append plus a counter; the verdict is still returned | yes |
| D10 | Recheck of a dispatched reservation is refused; per-slice recheck is P5's | yes |

## 7. Unknowns the planner could not settle

- The verdict of run-0002 (running at the time of writing).
- Whether every Phase 4 key is already read through RiskLimitSet field names (C6 measures it).
- Whether L0 evaluate rejects an increase when limits are None (C4 engineer checks before relying
  on it).
- Whether F-R7-2 (margin type and leverage on ReservationView, HF:5336) still has a consumer; no
  plan line in this R11 list needs it.

## 8. Line ranges of the sub-tasks in this file

Every engineer reads section 3 (lines 63-91) and section 2 (lines 44-62) as well as their own range.

| Sub-task | Lines | Gate label |
|---|---|---|
| R11-C1 Settle the running canonical gate | 94-107 | R11-SCOPE-NATIVE-EMPTY-CANONICAL |
| R11-C2 Reservation lifecycle on the stored ledger | 108-135 | P4-R11-C2 |
| R11-C3 Ephemeral virtual book and re-deriving paper guard | 136-177 | P4-R11-C3 |
| R11-C4 Book-selected guard/ceiling sources and limit set | 178-215 | P4-R11-C4 |
| R11-C5 Production collector | 216-252 | P4-R11-C5 |
| R11-C6 Composition root and K8 | 253-275 | P4-R11-C6 |
| R11-C7 RiskEngine.evaluate and INV-20 | 276-331 | P4-R11-C7 |
| R11-C8 RiskEngine.recheck | 332-360 | P4-R11-C8 |
| R11-C9 Portfolio, second grant, all mutations, R11 acceptance | 361-381 | P4-R11 |

Hand-offs: lines 382-398. Decisions: lines 399-413. Unknowns: lines 414-422.
