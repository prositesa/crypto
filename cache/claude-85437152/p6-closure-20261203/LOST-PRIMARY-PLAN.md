# P6R-09 lost-PRIMARY recovery: witness status and production-wiring plan

Owner: Claude 85437152 (P6-TO-CLAUDE-FULL-CLOSURE-20261203). Written 2026-12-03 against
`claude/p6-lost-primary-20261203`, which starts from `origin/claude/p6-closure-20261203` 958f6847f3.
Ownership was read from origin/main 4cf9df7604, P9 `codex/p9-ensemble` c911da1128 (PR31) and
P11 `codex/p11-position-management` 5211e5006e (PR28). This file is a plan only: no product code
has changed.

## 1. Requirements in force

- P5S06-ORPHAN-POSITION-AUTO-20261127 and its 2026-12-01 clarification (readme-answers 2632-2636).
  The account belongs to the bot. Place a reduce-only exchange stop at once, rebuild the record
  from exchange orders and fills, and manage the position under the normal risk rules. Nobody is
  asked. Keyless proof is required for a full fill and a partial fill, each lost before the stop,
  and for the rebuild after restart.
- P6-ORPHAN-TEMP-PROTECT-BRAIN-REVIEW-20261201 (readme-answers 2812-2814).
  - Risk sets a temporary stop within the approved limits; the brains then choose stop, continue,
    close or re-study.
  - No invented price and no unrelated declaration. A missing record is never a reason for an
    automatic close.
  - Entries stay blocked until reconciliation and the records are coherent.
- si-design ADDENDUM P5S06-LOST-PRIMARY-SI9-AUTO-RECOVERY-20261127 (PLAN.md 3922-3926). This is a
  GO LIVE blocker. Keep the measured RED DIAG-P5-LOST-PRIMARY-3328115-XB and its witness at
  `.cache/integration/p5-to-p6-lost-primary-20261127/MANIFEST.json`.
- report.md 108 and 120-129. The final SI9 run must observe a stop for the filled quantity in
  every lost-record case. After restart it must read venue orders and fills, verify durable
  ownership and prove that the entry was sent once.

## 2. Step 1 (done): the composed witness, before any product change

- Commit: c07c3a75c0. It is test-only and adds
  `tests/unit/service/test_lost_primary_si9_witness.py`. Nothing is under a safe-box tree, so no
  MANIFEST row is needed.
- Pre-gate: `pregate.py <wt> --base origin/claude/p6-closure-20261203` is GREEN.
  - FENCE-GUARD GREEN net_new=0.
  - `PREGATE-AFFECTED ["tests/unit/service/test_lost_primary_si9_witness.py"]`; leg A covers the
    same file because it does file I/O.
- Nodes (UNRUN-PENDING-LINUX; x86 DIAG to measure today's first failure):
  - `tests/unit/service/test_lost_primary_si9_witness.py::test_lost_primary_temporary_stop_account_recovery_and_restart[own-entry-full-fill]`
  - `...[own-entry-partial-fill]`
  - `...[no-prefix-full-fill]`
  - `...[no-prefix-partial-fill]`
- Composition.
  - Venue: one E6 Binance account model (FakeBinance). The SIM adapter
    `trader.adapters.sim.exchange.SimExchange` has no Binance REST surface that the SafeBox Guard
    can read; FakeBinance is the venue that test_lost_primary_native.py already shares between
    Guard and Core.
  - SafeBox: the production `compose_guard` with `sbx.production_guard_config` (meta={}), an empty
    economic ledger and no B1 star, running the gate `protect()` phase.
  - Core: FULL recon through NativeReadOpener and SboxGateReader, inside `compose_records` (the
    real ExecutionFactory, ExecEngine and NativeEntryAdmission) with NativeLocalStateSource.
  - Restart: the Guard reboots on the same stars, ledger and journal. The Core reopens its Store,
    rebuilds DurableRiskPublication and runs a second FULL. Only the USD_M reader is used
    (COIN-M-REMOVED).
- Assertions, by requirement.
  - Protection: exactly one MARK_PRICE STOP_MARKET reduce-only stop (closePosition, or
    reduce-only with quantity equal to the fill). The venue position equals the fill. The trigger
    is on the loss side.
  - Temporary path:
    - facts come from the actual venue: entry 60000, mark 60000, quantity = fill;
    - W <= equity x risk fraction;
    - one GUARD_TEMP_STOP_RISK event, and the placed trigger equals the latest temporary-risk
      event price;
    - a GUARD_TEMP_STOP_BRAIN_REVIEW event;
    - `entry_stops()==()`, no B1 star before boot, and no userTrades or income read.
  - Entries held: G3 `freshness_refusal` is UNRESTORED on both SafeBox boots. Core
    `recon.entry_code` is set before reconciliation.
  - Ownership:
    - exactly one exposure with origin RECOVERED_ACCOUNT, `original_response is None` and the
      venue order id and client id;
    - one fill of the filled quantity;
    - working_stop is the Guard stop (gps cid, algoId), protection_join is VERIFIED and D9 RC-P01
      is MATCH;
    - Core never cancels the stop.
  - Restart:
    - the Store inventory and a fresh FULL show the same RECOVERED_ACCOUNT exposure and stop, with
      no new dispatch;
    - the venue still holds one stop;
    - there was exactly one PRIMARY POST and no reduce-only close POST;
    - Core sent GET requests only.
- This replaces the deleted `[filled-no-stop]` node (test_lost_primary_commit.py:132) and closes
  the gap that the partial-fill Guard case relied on a retained declaration
  (lost_primary_guard_support.py:151).
- Next: the coordinator runs the x86 DIAG (leg B, plus leg A) on c07c3a75c0. A product change
  starts only from the first failure it measures (AGENTS rule 4).

## 3. Measured state of the management chain (source at c07c3a75c0)

Implemented components, with component DIAG evidence only:
- Guard temporary stop: position_risk.temporary_stop and GuardProtectSteps._temporary
  (shell.py:4598). The temporary entry is retired after the stop ACK (shell.py:4052).
- Account recovery: `_recover_primary` (recon_runtime.py:2088). An own `ent` fill whose gate SENT
  was lost falls to `recover_account`, which gives RECOVERED_ACCOUNT (recon_runtime.py:2132-2156).
- Guard-stop join: `_working_guard_stop` (recon_runtime.py:1895) needs the gps role, OWN, the gate
  SENT body and `covers()`.

Present, but nothing in production calls them:
- NativeLocalStateSource methods:
  - `capture_management_pack` (recon_runtime.py:629)
  - `submit_captured_management` (:764)
  - `transact` (:922)
  - Only tests/unit/service/test_recovered_management.py calls them (1218, 1243, 1261).
- sys/service/recovered_management_execution.py (no src importer):
  - `issue_management_horizon` (:469)
  - `RecoveredManagementIntake` (:290)
  - `commit_management_delivery` (:190)
  - `recovered_management_pending` (:394)
  - `execute_recovered_management_pending` (:437)
- execution/recovered_account_management.py: `RecoveredAccountManagement` (:255). Its ports
  `RecoveredManagementSource` (:79) and `RecoveredManagementGuard` (:87, "the existing KernelGuard
  adapter") have no production implementation. Only test fakes exist: FreshSource and Guard in
  tests/unit/execution/test_recovered_account_management.py:114,134.
- sys/service/recovered_management.py: `RecoveredManagementPackSource` (:123),
  `recovered_management_job`, `submit_recovered_management` (:368). No src caller.
- `RiskEngine.evaluate_recovered` (risk/engine.py:1316) exists.
  `SystemWriter.submit_system` is implemented by ExecEngine (execution/engine.py:1280).
- Brain side: sys/service/brain.py:511 builds `ManagementReviewResults(journal)`. No src code
  drains `.pending()` into an intake.

The LIVE host itself is not composed in production:
- `NativeReconRuntime` is built only by `NativeVenueFinisher` (native_execution_registry.py:96),
  and nothing in src constructs that.
- execution_bootstrap.py:984 builds `RuntimeInputs` with no `registry=`. So
  `runtime_inputs._start_execution` (:1302) refuses with NATIVE_AGGREGATE_STARTUP_REQUIRED, and
  `bind_startup` (:1261) has no caller.
- This is the report's open item 5cc ("seed/session/registry wiring and native service lifetime
  are still unfinished", report.md:262). REMAINING.md says it has no map item.

## 4. Target production wiring

One new owner module, `src/trader/sys/service/recovered_management_service.py`. It adds no second
queue, parser or manager (HANDOFF:135 P9 lease). It is composed per native source:

1. Trigger.
   - After each FULL adoption, read `recovered_account_positions(audit)`.
   - For each RECOVERED_ACCOUNT position that has no live, decided request, start one cycle.
   - The source already refuses a second capture with RECON_MANAGEMENT_ORIGINAL_REQUEST_BUSY.
2. Horizon. Before the first I/O, call
   `issue_management_horizon(core_clock, context_identity_reader, original_request_ref,
   deadline_utc_ns)`.
   - original_request_ref is deterministic from scope, trade_ref and state_ver.
   - The deadline comes from an existing registered key; no new constant.
   - The brain journal persists the horizon together with the request (ManagementReviewRecordV2).
3. Capture: `source.capture_management_pack(producer=RecoveredManagementPackSource(store,
   financial, machine, settings, scope), producer_ref, horizon, identity)`.
4. Brain: `recovered_management_job(pack, provider/account/model of the existing role selection,
   ...)` then `source.submit_captured_management(runtime=<BrainRuntime of sys/service/brain.py>,
   job)`.
   - P9's one queue holds the durable request and debit.
   - In the keyless Phase 6 no provider is signed in. The cycle therefore stays HELD: the
     temporary stop stays and RE_STUDY stays pending. Real-provider acceptance belongs to
     P7/P8 (SIGNIN-AT-P7-P8).
5. Delivery.
   - The one drain of `ManagementReviewResults.pending()` routes recovered-scope deliveries to
     `RecoveredManagementIntake(transaction=source, clock, study_transition=<RE_STUDY
     lifecycle>, instruments, context_identity, replacement_gap_ms).deliver(d)`.
   - `deliver` runs `source.transact`, then `commit_management_delivery`, and appends
     PENDING_ACTION in the same Writer transaction.
   - A duplicate delivery_ref returns DUPLICATE.
6. Execute: run `execute_recovered_management_pending(pending, risk=RiskEngine,
   execution=RecoveredAccountManagement(clock, source=NativeRecoveredManagementSource,
   guard=NativeKernelGuard, writer=ExecEngine, desk=ProtectionDesk))`.
   - HOLD or RE_STUDY: NO_EFFECT; the temporary stop stays.
   - REDUCE or CLOSE: a reduce-only SYSTEM order through the gate.
   - TIGHTEN_STOP: a ProtectionDesk move that replaces the temporary stop under the gate's
     tighten rule.
   - An expired horizon: HELD STALE_INTENT; nothing is ever resent.
7. Restart.
   - The Guard reuses the live stop; no second temporary stop.
   - Core FULL re-reads venue orders and fills against the saved Store rows.
   - Saved pending commands run once within their saved horizon.
   - Brain deliveries replay with idempotent intake.
   - A captured but unsubmitted request is not reissued (`completed_management_capture`).
8. Two new production adapters, in the same new module:
   - `NativeRecoveredManagementSource`: current position, evidence_ref and freshness from the
     Store via recovered_risk_source.py, primary_recovery evidence and freshness snapshots, the
     instrument spec, venue capabilities and the GateEnvelope.
   - `NativeKernelGuard`: checks that evidence_ref is equal, the facts are fresh, there is no
     HALT or kill, the action is reduce-only, and no entry authority exists.
9. Host.
   - `NativeRuntimeInputs` (runtime_inputs.py) creates one coordinator per native source after
     `source.start`, and retires it in `_quiesce` before the sources.
   - execution_bootstrap.py passes in the brain service handle.
   - Composing the native registry (5cc: VenueRegistry finalize with NativeVenueFinisher, then
     `bind_startup`) is a prerequisite for this to run in LIVE.
10. Entry hold.
    - The Guard already holds entries with UNRESTORED (economic_pending /
      economic_source_pending) until the economic owner is coherent.
    - Add no new Core hold unless the DIAG measures entries reopening while the records are
      incoherent.

## 5. Files and ownership

How to read the table:
- "P9/P11 diff" means the file is in `git diff --name-only origin/main...origin/<branch>`.
- "Lease" cites origin/main docs/HANDOFF.md.

| File | Change | P9 diff | P11 diff | Lease / release needed |
|---|---|---|---|---|
| src/trader/sys/service/recovered_management_service.py (NEW) | coordinator plus the two adapters | - | - | none (new P6 file) |
| src/trader/sys/service/runtime_inputs.py | own and retire the coordinator per native source | - | - | P6-owned |
| src/trader/sys/service/execution_bootstrap.py | pass the brain service handle; native registry composition (5cc) | Y | - | RELEASED hunk from P9 (or land after PR31) |
| src/trader/sys/service/app.py | only if the brain-service handle cannot travel through execution_bootstrap | Y | - | RELEASED hunk from P9 if touched |
| src/trader/sys/service/native_execution_registry.py | build NativeVenueFinisher in production (5cc) | - | - | P6-owned |
| src/trader/sys/service/recovered_management_execution.py | only the fixes the DIAG measures (expected: none or small) | - | - | RELEASED back from P11: HANDOFF:83 released it to P11 Root ef34 on 2026-12-01 |
| src/trader/execution/recovered_account_management.py | only the fixes the DIAG measures | - | - | RELEASED back from P11 (HANDOFF:83) |
| tests/unit/execution/test_recovered_account_management.py, tests/unit/service/test_recovered_management_intake.py | direct tests, if those files change | - | - | RELEASED back from P11 (direct tests, HANDOFF:83) |
| src/trader/sys/service/recon_runtime.py | post-FULL trigger hook, if one is needed | - | - | P6-owned |
| src/trader/sys/service/recovered_management.py, src/trader/sys/service/recovered_risk_source.py, src/trader/risk/recovered_management.py, src/trader/store/repos/primary_recovery.py | only the defects the DIAG measures | - | - | P6-owned |
| src/trader/agent/brain/management.py, src/trader/agent/brain/runtime.py, src/trader/sys/service/brain.py, src/trader/sys/service/brain_account_context.py, src/trader_domain/{brain_management,brain_management_context,manage_review,management_horizon}.py | NO edit planned: call the existing APIs only | Y | Y | P9 lease HANDOFF:135; any hunk needs RELEASED from P9 and P11 |
| src/trader/execution/protection.py, src/trader/execution/engine.py | NO edit planned: existing Desk move and submit_system | - | Y | RELEASED from P11 if a hunk is ever needed |
| src/trader/config/keys.py (only option B in section 7) | dedicated exit boolean | Y | Y | RELEASED from P9 and P11, or a later branch |
| tests/unit/service/test_recovered_management_si9.py (NEW) | composed management witness: HOLD, REDUCE, CLOSE, TIGHTEN_STOP, RE_STUDY, then restart | - | - | none |
| tests/unit/service/test_lost_primary_si9_witness.py | already committed (c07c3a75c0) | - | - | P6 |
| tests/unit/brain/test_management_runtime.py (helpers imported, not edited) | none | Y | Y | needs a release only if edited |
| docs/evidence/phase-6/report.md (108, 120-129, 235-244), docs/HANDOFF.md | rows and receipts; the RELEASED requests | - | Y (HANDOFF) | P6 report; HANDOFF by protocol |

RELEASED requests: one batched HANDOFF line each, to send before any source edit.
- TO P11 Root ef34 (PR28): return recovered_management_execution.py,
  recovered_account_management.py and their direct tests (released to P11 at HANDOFF:83 from
  8eca4c9; P11's branch does not change them today). P6 needs them for the SI9 GO LIVE blocker.
  Also agree the delivery routing: P11's branch adds "ONE normal-PAPER review scheduler"
  (sys/service/management_reviews.py) that drains the same `ManagementReviewResults.pending()`.
  Either that scheduler routes recovered-scope deliveries to `RecoveredManagementIntake`, or each
  drain filters by scope. Two unfiltered drains of one journal are not allowed.
- TO P9 Root 01a23055 (PR31): a bounded hunk release in execution_bootstrap.py (the brain
  handle and the native registry composition), and app.py only if needed. Confirm that P6 uses
  `submit_management_review_job` and `ManagementReviewResults` as they are, with no edit to
  management.py, runtime.py or brain.py.

## 6. Tests and evidence

1. The x86 DIAG of the step-1 witness (4 nodes). Fix only the measured first failure; each fix
   commit carries its measured cause.
2. A new composed management witness that builds on the step-1 scenario.
   - It uses the same E6 account, Guard and Core, plus the real BrainRuntime with the fake CLI
     (helpers from tests/unit/brain/test_management_runtime.py, imported only).
   - HOLD and RE_STUDY: no venue write; the temporary stop stays.
   - REDUCE: one reduce-only SYSTEM order for the reviewed quantity.
   - CLOSE: one reduce-only close of the actual position; the stop is retired after flat.
   - TIGHTEN_STOP: a Desk move replaces the temporary stop, still exactly one live stop.
   - Restart between delivery and execution: the pending command runs once within its saved
     horizon; an expired horizon gives HELD STALE_INTENT with no send.
   - Write it, run an x86 DIAG, and only then wire.
3. Prerequisite: the fd18d48e uncertain-delivery fixture RED is P6R-07. Adopt P9 75d2113a03 by
   content.
4. qualify.py focused leg B plus the leg-A subset on the exact clean head, then one integrated
   independent review of the real source delta. The native proof follows in the P6 final train
   on test 172.31.0.3.

## 7. Mapping the evidence to an exit row

None of P6-01..11 (keys.py:189-205) names lost-PRIMARY.

- Recommended (A): P6-10 `final_train_integrated_acceptance_pass`.
  - The four step-1 nodes and the management witness nodes become named members of the final
    train (x86 whole gate plus the router run on test) and of its integrated review.
  - report.md adds the row "Executed position whose original PRIMARY record is lost" in the
    Phase 5 handoff table (108) and in 120-129 and 235-244, with the receipts, and keeps RED
    3328115 as history.
  - GO LIVE stays refused through `phase_gate`: live_gate.py:4 (live_lock_open, rows
    1..live_requires) and golive_package.py:41 ("locked until all phases pass"). So "GO LIVE
    refuses until the fix and its test pass" holds once P6-10 names these nodes.
- Option (B): a dedicated boolean `lost_primary_recovery_pass` (P6-12) in PHASE_EXIT_NAMES.
  - This needs keys.py hunks that P9 and P11 also change, and it changes the P6 exit list.
  - Recommend B only if the user wants the GO LIVE gate to name this case separately.

## 8. Risks

1. The production host is missing. The LIVE native registry is not composed (5cc). The
   coordinator can be wired and witnessed in the composed rig, but it runs in LIVE only after the
   registry wiring lands. Track that wiring as an explicit item, not under this one.
2. Duplicate drain with P11's normal review scheduler (see section 5). If it is unresolved,
   deliveries could be misrouted or acknowledged twice.
3. The first DIAG failure is unknown. Possible first failures are listed below; fix only what is
   measured:
   - the Guard placing the temporary stop on the E6 venue model;
   - the Core joining a gps stop to a RECOVERED_ACCOUNT exposure;
   - D9 for an account exposure;
   - the reopened gate journal's write.status for the stop;
   - the reopened durable risk publication.
4. Partial fill. The 0.005 case leaves the PRIMARY remainder resting.
   - The witness forbids a second PRIMARY POST and an automatic close.
   - It does not fix what happens to the remainder. If a cancel or adoption is needed, ask the
     user only if the decisions do not settle it. RC-FT18 precedent: cancel an unfilled resting
     order from an old backup.
5. Keyless brains. Without a signed-in provider the management cycle stays HELD. The temporary
   stop is the protection until the P7/P8 portal session.
6. Two releases are pending. Source edits to the P11 files wait for P11's RELEASED. P9 hunks
   wait for P9's RELEASED or land after PR31.
7. Cost. The last B130 attempt passed 21,600 s. Keep the qualification on the tool-selected
   focused scope.

## 9. Order of work

1. x86 DIAG on c07c3a75c0 (run by the coordinator); record the first failure.
2. Send the two batched RELEASED requests to P11 and P9.
3. Fix the measured step-1 failures (P6-owned files first), one commit per measured cause, then
   rerun the DIAG.
4. Write the management witness, run its DIAG, then wire the coordinator and adapters (section 4)
   and compose the host (5cc prerequisite).
5. qualify.py focused legs and the integrated review; then the final train, the report rows and
   the P6-10 evidence.
