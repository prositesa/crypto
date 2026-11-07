# MV21 library part: VenueRegistry, per-venue start sequence (Claude, 2026-11-06)

Branch `claude/p5-mv21-registry` from origin/main 0d241ea1e. Owner: Claude (user decision
2026-11-06: MV21, MV23, MV24 to Claude). Service wiring (E17, `trader.sys.service`) is Codex's and
is DEFERRED (section 5). (Written in the worktree's ignored .cache: the isolated agent may not
write the canonical C:/Users/NSDAA/CRYPTO/.cache; copy it there at integration.)

## 1. Plan lines covered

- `.cache/mv-design/PLAN.md` 1632-1657 (### MV21): VenueRegistry, VenueBundle, build_registry;
  per venue RateGovernor, ClockOffsetEstimator + K3 gate (Bybit 500 ms, OKX 5 s), Recon, Guard
  jobs, private stream, circuit breakers; S0-S4 global, S5-S8 per venue IN PARALLEL, S9 per venue
  then aggregate, aggregate entries open once every CONNECTED venue passed S8 or is UNKNOWN;
  AccountReader per venue feeds RiskInputs.accounts; locks per (venue_id, symbol), book lock per
  BOOK; venue I/O never blocks core's loop; engines get ports from the registry only.
- `.cache/mv-design/PLAN.md` 351-355 (rule MV-0): an UNKNOWN/stale venue contributes 0 to E_agg
  and still counts its exposure in full at its last reconciled quantities (M21-3).
- `.cache/mv-design/PLAN.md` 255 (4.1: one key, one wallet, one reconciliation, one clock
  estimator, one rate-pool family per venue), 322 (4.3: one RateGovernor, Recon, clock
  estimator and private stream per venue), 489 (4.6 VenueState UNKNOWN: reads failing, equity
  0, protection on).
- `.cache/p5-design/PLAN.md` 819-824 (K3), 891-912 (7.6 S0-S11), 950-953 (7.8 (f) the EXCHANGE_FAULT
  input: exec.fault.unknown_trip_count 3 within exec.fault.unknown_trip_window_s 3600), 2109
  (AMENDMENT 4 E4: locks per (venue_id, symbol)), 2113-2115 (E11 RateGovernor and K3 per VenueId;
  E13 S5-S8 per venue in parallel; E17 VenueRegistry composition).
- `.cache/kr-design/PLAN.md` 1918 + 2180: the Kraken bundle's K3 alarm venue.kraken.clock_alarm_ms
  2000; "three venues" reads "four venues" in the MV21 registry (the table is total over VenueId).
- `src/trader_domain/risk_aggregate.py` docstring: "carrying its last reconciled snapshot into the
  inputs is a hand-off to MV14b/R11" -> the registry's per-venue account port does it.

## 2. Public names (new files only)

`src/trader/sys/venues/__init__.py` (package docstring names the MV plan; MV_PACKAGES row).

`src/trader/sys/venues/registry.py`:
- `VenueRegistry` (SCOPE-LATER reserved name: MV_GRANTS row + PINNED_MV_RESTRICTED row),
  `VenueBundle`, `VenueSpec`, `VenueParts`, `build_registry`;
- `VenueClockGate` (one ClockOffsetEstimator per venue, ClockOffsetPolicy.offset_alarm_ms per
  venue = K3; `DEFAULT_CLOCK_ALARM_MS` total over VenueId: BINANCE 500, BYBIT 500, OKX 5000,
  KRAKEN 2000);
- `VenueBreaker` (7.8 (f) per venue, the venue's EXCHANGE_FAULT input);
- `VenueLocks` ((venue_id, symbol) locks; one book lock per RiskBook);
- `VenueIo` (one worker thread per venue for any blocking venue call);
- `RetainedAccountReader(ReconAccountReader)` (per venue; keeps the last RECONCILED AccountState,
  optional durable seed/persist ports), `VenueAccountPort` (AccountReader of one venue for
  VenueSources.account), `RegistryAccounts` (AccountReader over every venue);
- Protocols: `StartLane`, `VenueStream`, `GuardJobs`.

`src/trader/sys/venues/start.py`:
- `VenueStart` (the orchestration), `VenueStartPorts`, `VenueStartReport`, `VenueProgress`,
  `VenueStepRecord`, `LaneRead`, `AggregateRestore` (Protocol), `ReconStartLane` (adapter over the
  EXISTING `Recon` + `RepairExecutor`: the same calls `RecoverySequence` makes).

## 3. Ports / existing classes reused (not rewritten)

`trader.execution.rate.RateGovernor` + `VenueRatePolicy` (one governor per venue, bound to that
venue only); `trader_domain.clock.ClockOffsetEstimator`, `ClockOffsetPolicy`, `AsyncTimeSource`;
`trader.recon.recovery.BootClockGate`, `SafeBoxStatus`, `SafeBoxState`, `JournalScan`,
`BookRestore`, `StartStep`, `StartState`, `STABLE_ATTEMPTS`; `trader.recon.recon.Recon`;
`trader.recon.repairs.RepairExecutor`, `RepairOutcome`, `working_entries`;
`trader.recon.account.ReconAccountReader` (subclassed, unchanged); `trader.execution.guard.Guard`
fits `GuardJobs`; `trader_domain.risk_ports.AccountReader`; `RiskCode`.

Order: S0 (every venue's estimator round, bounded; global K1 wall/stability; a venue whose round
is not USABLE gets no signed request: UNKNOWN), S1 store, S2 (every venue's round, bounded: K3
skew per venue), S3 journal scan, S4 (every venue's stream opened, bounded). Then ONE task per
venue: S5 FULL boot read per book -> S6 -> S7 protect first -> S8 entry-gate cancel + other repairs
-> S9 FULL read + per-venue restore -> S10 -> S11. run() waits for every venue's S9 or the
deadline; a venue still short of S9 is marked UNKNOWN (its exposure kept, its lane keeps running so
protection continues and a late pass clears UNKNOWN); then the aggregate restore per durable book
(with the UNKNOWN set) opens aggregate entries.

## 4. Tests and mutations (tests/unit/sys/venues/)

- three venues, one stuck: the others protect (S7) before the stuck venue's deadline; UNKNOWN
  marked; aggregate opens; late release clears UNKNOWN and protects it;
- real E13 Recon/RepairExecutor lane (SimExchange) beside two fakes;
- per-venue governors distinct and bound to one venue; K3 per venue (1.2 s offset: Bybit skewed,
  OKX not); breakers, locks and I/O per venue;
- kill -9 at each start state: SIGKILL child (pattern of tests/hardening/h2/cp_pwr_child.py and
  tests/unit/store/support.py spawn/pidfd) over file-backed fake venues, restart in the parent:
  one stop per position, no entry left, UNKNOWN venue's exposure kept from the persisted snapshot.
  No Core writer is opened (no Store), so FUNCTIONAL_JOURNAL_WAIT_MS has no wait to bound here.
- In-suite mutations (tests/hardening/h2/mutants.py, call-phase AssertionError kills): M21-1
  serial start, M21-2 a shared governor across venues, M21-3 an UNKNOWN venue's exposure dropped.

## 5. DEFERRED (Codex E17 / PR130 integration train) and the exact lines the wiring will touch

On origin/main 0d241ea1e:
- `src/trader/sys/service/app.py` 169-178 `ServicePorts`: add a `venues: VenueRegistry | None`
  field (and feed `protection` 178 from the registry's lanes); 191-204 `production_ports`: call
  `build_registry` with one `VenueSpec` per connected venue (Settings: rate policy, clock alarm,
  breaker keys); 412-422 `run_service`: after `await runtime.hub.start()` (412) and before
  `await server.start()` (422) build `VenueStart(registry, ports)`, `await start.run()`, then
  `owned.push_async_callback(start.close)` and `owned.callback(registry.close)` next to 424.
- `src/trader/sys/service/exec_wiring.py` 38-58 `compose_trade_face`: its caller passes
  `registry.bundle(VenueId.BINANCE).governor` (48 stays `GovernorRateSource(governor, venue=...)`).
- `src/trader/sys/service/trade_rates.py` 73-90 `GovernorRateSource`: unchanged, one per venue.
- The VenueSources composition of the R11 collector (none in the service on main yet; PR130's
  oms_runtime.py is the expected home): `VenueSources(account=registry.account_port(venue), ...)`.
- Config keys (venue.<v>.clock_alarm_ms, venue start deadline, exec.fault.unknown_trip_count and
  _window_s) are not registered here: the library takes values; the wiring reads Settings.
- MV22 (VenueSupervisor) feeds the VenueState machine READS_FAILED / CLEARED from
  `VenueRegistry.is_unknown`; MV14b/R11 consume `RegistryAccounts`.

## 6. Existing files touched (only the needed lines)

- `pyproject.toml`: AR-P-05-TRADEFACE and AR-P-10-ROOT-ONLY `source_modules` + "trader.sys.venues",
  "trader.sys.venues.**" (the frontier tests reject an uncovered core module);
- `tests/architecture/rules/contracts.py`: `P5_TRADE_FACE_SOURCES` + the same two entries;
- `tests/architecture/rules/scope_mv.py`: `MV_PACKAGES` + "trader.sys.venues"; one SCOPE-LATER
  grant "class VenueRegistry" (reserved for MV12-MV23); its PINNED_MV_RESTRICTED row;
- `tests/unit/boundary/test_scope_mv_rule.py`: the MV_PACKAGES pin.
No store migration.

## 7. Review fixes on head 0d453ce3d (Claude, 2026-11-07; review ACCEPT_WITH_FIXES)

Plan lines: MV PLAN 1642 ("a stuck venue never delays another venue's protection") and 1648-1649
(tests: one venue stuck; kill -9 at each state); P5 PLAN 818 (K1), 891-912 (7.6 S0-S11; S9
"A durable book stays UNRESTORED until this step"); KR PLAN 2180 (four venues).

- Global part of the start is ONLY: S0 (K1 wall time vs the persisted mark and realtime-minus-
  monotonic stability via `BootClockGate.state(None)`; the safe-box state), S1 store, S3 journal
  scan. Each venue's lane runs its OWN S0 estimator round + K1 (`BootClockGate.state(estimate)` must
  be READY, else UNKNOWN `K1:<state>` at once, nothing sent, no stream login), S2 round + K3 skew +
  K1 again, S4 stream open, then S5-S11 as before. `DEFAULT_STEP_DEADLINE_S` now bounds only that
  venue's own round/stream open (engineering bound, no plan key; no barrier across venues).
- `VenueStartPorts.durable_books`, `venue_restores`, `aggregate_restores` required (no default, as
  E13 `RecoveryPorts`); `VenueStart.__init__` refuses a durable (book, venue) lane without a venue
  restore and a durable book without an aggregate restore (`VENUE_START_RESTORE_MISSING`).
- `_restore_aggregate(retry=True)` skips RESTORED books; AGGREGATE "OPEN" is recorded once, a retry
  that restored something records "RETRY;...". A durable book that no known venue reconciled is
  not reconciled (`bool(known) and ...`, E13 `_reconciled`).
- `VenueSpec.guard` / `VenueBundle.guard` required (MV PLAN 1641 "Guard jobs" per venue). A bundle
  refuses a governor that serves any other venue; the registry refuses any per-venue part shared
  by two bundles (M21-2 structurally impossible; the M21-2 check turns that refusal into its
  AssertionError). `VenueRegistry.wall_step()` invalidates every venue's samples (the hook the
  service hands to `BootClockGate(on_step=...)`).
- A late venue never enters `live_venues` / never re-settles `state` (fail closed); MV22/the service
  re-judges its LIVE resume. Documented and asserted.
- Tests run FOUR venues (Kraken PF_XBTUSD, USD pool). New: one venue's time endpoint AND stream hang
  (others' S7 within the venue deadline and before its UNKNOWN; mutation M21-B global round
  barrier), K1 stream never opened (mutation M21-K1 opens it anyway), retry_restore (3 cases),
  missing restore refused, required ports pinned, shared parts refused, wall_step.
- Kill points: global S0, S1, S3; per venue S0, S2, S4, S5, S6, PLACED, S7, CANCELLED, S8, S9, S10,
  S11; marks UNKNOWN and LATE (child with Bybit stuck); AGGREGATE; END. The restart's deadline is
  OUTER_S (fsync headroom) and the within-deadline assertion is restored.

Deferred (open MV21 acceptance blockers; MV21 is NOT complete, this is the library slice):
durable seed/persist store of the last reconciled account (Claude; candidate existing facility
`account_snapshot` 0001_core.sql:640 + `position`; non-blocking persist; product kill -9 witness);
E17 service wiring incl. config keys venue.<v>.clock_alarm_ms, start deadline, exec.fault.*
(Codex); adapters using `VenueIo`; running Guard jobs; BootClockGate on_step -> registry.wall_step
wiring; each venue's Recon and signer on its own estimator; legs A+B and router arm64 legs.
No store migration.

Evidence (source a55bbaed7, pushed fast-forward over 0d453ce3d to claude/p5-mv21-registry):
leg A MV21-A-a55bbaed7 GREEN 1706 passed (631.6 s); leg B MV21-B-a55bbaed7 GREEN 1706 passed
(686.8 s); scope tests/unit/sys/venues tests/architecture tests/unit/boundary/test_scope_mv_rule.py.
Logs beside this file. ruff check, ruff format --check and mypy --strict clean on the 9 MV21 files.
Router arm64 legs not run (not asked of this step; still required for acceptance).
