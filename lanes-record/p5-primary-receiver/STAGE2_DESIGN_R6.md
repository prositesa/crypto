# Stage 2 design, revision 6: native PAPER PRIMARY effect receiver

Status: DESIGN ONLY. No source was edited or committed. No test, Docker, router or network use. The worktree `C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_e69b5321-24b-6` is clean and detached at the receiver-branch head c52642540. Reading was host-only (git show, grep, sed). Nothing here claims runtime, native, gate or phase acceptance. Every behavioural statement is a Linux control in the slice list.

## 0. Basis and notation

**S0h (current S0 head) = `origin/claude/p5-primary-receiver` c52642540.** It is built in this order:
1. 3fa4d014b, which is:
   - f8d1f103c: ordinary merge of exact 04e44aca2 into d838e68d2;
   - a2256a54b: merge of exact bee85fd0c;
   - cc4be4577: merge of exact 471a58ea9;
   - union 5477beb7 applied as written.
2. be076ee02: Root patch 385aff29, the pre-economic `economic_install_clock` None. Without it, every PAPER runtime start failed on 3fa.
3. 1b8d70c3c: typed holder-surface refusal in `_economic_originals`.
4. 25c613d36 and c52642540: Root Q2 capture set R2 4f887ca5 in the paper.py class census, plus its format fix.

**Measured hashes at S0h:**

| File | Hash | Note |
|---|---|---|
| STORE paper.py | 8d7bec38 | 4100 lines |
| RISK paper_risk.py | 44db01e2 | |
| PFS paper_financial_source.py | 239848d9 | 5813 lines |
| NP native_paper.py | 7e8a804c | |
| RT paper_runtime.py | fa5af41d | |
| SVC paper_service.py | b5cbd9d2 | |
| SPP paper_protection.py | 27a931e3 | |
| PPS paper_protection_source.py | 48e1f057 | |
| PROD paper_protection (service) | a1cf9149 | |
| nf paper_recovery.py | f0712faf | |
| V venue.py | 5dde857f | |
| conn connection.py | 047e386c | |

- STORE lines below 3961 equal their 3fa lines.
- PFS lines are shifted from 3fa.
- Every bare `FILE:n` is an S0h line.

**Root's delivered Q2 helpers.** They are static-only on PR174 6a6da2877 (SPP sha 38dc52fe; ABI file ADDITIVE_ABI_AND_SHARED_CAPTURE.json 2eb600e1). They are written `SPP@6a6d:n` and are an input of S-P2, not part of S0h.

**Binding inputs, all read in full:**
- SIX 6d7b350f;
- FOUR c217cd9a, with support 5c6dad64 and ABI plan bcf08403;
- Q3 consumer plan 9c2cf0ef;
- BOUNDARY_RESPONSE 4cb3d807 (19:58): the returned-capture correction is required;
- REMAINING 5895cb4c (20:08): Q1a, Q1b, Q4, Q5 and Q8 are decided;
- Root HANDOFF lines 20:08, 20:33 and 20:37.

Root has now decided Q1, Q4, Q5 and Q8. This revision implements those decisions and does not re-ask them.

**Short names:** STORE, RISK, PFS, NP, RT, SVC, SPP, PPS, PROD, V, conn, nf as in the table. EM = trader_domain/exec_machine.py. RR = trader_domain/risk_reservations.py. tools = trader/execution/tools.py. WT = store/writer_thread.py. ORD = sys/service/paper_order_records.py.

## 1. New measurements (read-only, S0h)

**M6-1 Venue read path and clock.**
- `PaperVenue._read` takes `venue._lock`. It uses `self._clock()` and returns NOT_SENT `paper:deadline` when the clock has passed the deadline (V:1287-1296).
- `_clock()` uses `market_operation_clock` only while a MARKET op owns the venue. Otherwise it falls back to `market.capture_clock()` (V:221-228), which needs the calibrated exchange time (market.py:36-41).
- `_install` uses `economic_install_clock`, which is None before the economic binding because of be076ee02, and then `self._clock()` (V:231-247).
- `_read` never enrolls or persists a Saved.

Consequences: the stage needs no `market_operation_clock` arm and no per-key funding cut, and the venue's own deadline check is reachable (live monotonic).

**M6-2 Writer FIFO.**
- The Writer is one worker (WT:59 `max_workers=1`). `run` is `wrap_future(_submit_work(...))` (WT:362-365).
- Cancelling the awaiting coroutine cancels only a Future that has not started (WT:176-178). A running job continues.
- So a barrier job submitted after job X completes only after X.

**M6-3 Post-commit order and source accounting.**
- The TX2/O2 JOURNAL path issues its receipt and accounts it BEFORE `self._trust = None; self._sync(...)` (STORE:1865-1874). The observed path does the same (STORE:1971-1980), and so does the SYSTEM path (STORE:2101-2116).
- `_account_journal_physical` (NP:3800-3869) is the single installer for JOURNAL and SYSTEM receipts. It never assigns `_source`.
- Every JOURNAL FULL today runs a non-incremental replay after commit (`_trust = None`, then the full branch of `_sync`, STORE:2588-2604). The configuration FULL alone extends trust (STORE:1716-1729).

**M6-4 Duplicates and host chains.**
- A PRIMARY EVENT_DUPLICATE twin already gets its own durable observed row with disposition DUPLICATE (PFS:2223; RISK:1820-1821; NP:1360-1362).
- Every observation of one host must chain `parent == previous observation` and end at that host's ECONOMIC publication (RISK:1792-1819). So any interleaved publication ends a host chain.
- With a financial owner, every `venue.refresh()` commits a new MARKET Saved (V:693-730). So each `refresh_market` call is a new host.
- The first observation of a host refuses any skipped non-Account delivery before its ordinal (RISK:1787-1788). The between-observation skip rule is at RISK:1811-1815.

**M6-5 E2 effects.**
- `_native_step` adds ADOPT and TWO_STABLE_READS whenever the prior state is UNKNOWN (EM:664-665). This includes resolution to a terminal state.
- QUERY on ABSENT adds ADOPT, INCIDENT, CHECK_EXCESS and TWO_STABLE_READS (EM:594-596).
- VERIFY_ORDER is appended to every STREAM step of a non-terminal prior order (EM:672-673), terminal candidates included. A QUERY adds VERIFY only through `_conflicting_step` (EM:637-639).
- A QUERY of a SENT non-terminal order that is now CANCELED or EXPIRED with known execution yields RELEASE_UNFILLED alone (EM:666-671).
- Reconciliation treats TWO_STABLE_READS as a pending check, like VERIFY (recon_model.py:4022-4029).
- VenueOrder has no observation-time field (venue_models.py:398-421). So "two stable reads" can be whole-snapshot equality.

**M6-6 Stage-1 enumerator.**
- `primary_effects_pending` re-reads every debt publication and every completion row, and re-verifies each against the current head on every call (RISK:1913-2003).
- The stage-1 oracle `_product_refuses_unverifiable_rows` (test_native_paper_primary_effect_receiver.py:564-580, called at 641-643) depends on exactly that.
- BEYOND_VERIFIED_HEAD is raised only when a row's debt lies beyond the given head (RISK:1249-1250).

**M6-7 Journal binding gap.** `_check_journal_binding` re-derives OrderEvidence STEPs only for observed.v1 origins (RISK:1838-1857). Any other OrderEvidence returns at RISK:1858-1863. So a QUERY STEP would go unchecked.

**M6-8 Root's Q2 helpers.**
- `checkpoint_consumption_candidate` calls ports[3] `protection_checkpoint_delivery(source, captured, writer)`, then `protection_delivery_lent(source, data.delivery)`, and returns None when that is False (SPP@6a6d:950-963).
- `ProtectionCheckpointDeliveryData` is at SPP@6a6d:245-254. `ProtectionDeliveryConsumption` (SPP@6a6d:257-271) carries `delivery` and `deadline_ns`.
- ports[3] is every FunctionType method of `NativePaperFinancialSource` (STORE:567-632). So new PFS methods appear there automatically, and their pins move with the file (lesson 33).

**M6-9 PPS read loan.**
- `ProtectionReads._read` counts `stage.reads` and uses `min(deadline, stage.deadline_ns)` (PPS:1321-1344).
- `query_current` finds the stage by `asyncio.current_task()` in `_BINDINGS` (PPS:1347-1355).
- `query_latest` and `query_install` run root and machine identity checks, with no read budget and no Writer custody check (PPS:1358-1393).
- PFS `latest` and `install` reach them first (PFS:3299-3301, 3350-3353).

**M6-10 Kernel-boot producer.** The engine `_boot_id` is bound into the records owner (ORD:229) and rechecked (ORD:780, 967). PPS uses `engine._boot_id` the same way (PPS:894).

**M6-11 No deferred foreign keys.** `git grep -i deferrable` over src/trader/store returns 0 matches. If COMMIT raises while `_in_transaction(conn)` is true, ROLLBACK runs (conn:795-812). Our body markers cannot tell COMMIT failure from success-then-error without a fresh read, which decision 3 forbids.

**M6-12 Service order.** SVC `_start` calibrates (SVC:557-561), runs `restore_startup_risk` (SVC:563-565), activates, enters the market Hub (SVC:582-589), then binds protection (SVC:590-594). Watching the Hub belongs to the production caller (SVC:595-596).

**M6-13 Recovery cut registry.** `NativePaperRecoveryCut` is Root's type (nf:137-160). PFS registers it in `binding.operating_cuts[cut] = witness` (PFS:320-322). The pre-FULL twin takes its inputs from the cut (PFS:4419-4428). So Claude can carry an expected working set in its own witness, with no Root field.

**M6-14 restore_operating_state fence.** It refuses only live work, binding.task and protection pending (PFS:4040-4061), so it is reachable after S9. It compares `repository._source` at STORE:1235.

**M6-15 Fresh Root review of the Q7 Desk adapter.** Two blocking items are still open on Root's side (Q7-DESK-TERMINAL-01, Q7-DESK-PROGRESS-02; root-q7-source-v1/INDEPENDENT_SOURCE_REVIEW.json). `receive_market` is WIP and unrun.

## 2. What changed from revision 5
1. **Q5 per Root.**
   - Option A is gone: no `binding.task` use by the stage, no stage branch or budget in the default latest/install arms, no `_ReceiverReads` adapter, no `market_operation_clock` arm, no per-key funding cut.
   - The single read is the RECEIVER role of the ONE PPS boundary. Root owns that hunk. Claude supplies `_PrimaryReadLoan` and its accessors (§3.2).
   - Interim: no stage venue read at all.
2. **QUERY origin gains `observed_boot_id`** from the registered engine boot. The evidence clock is the live original clock after the read, not a frozen cut (§3.3, §3.6).
3. **One source installer** inside `_account_journal_physical` for every JOURNAL and SYSTEM receipt. It is fed by the Store's post-commit `capture_source`, which the receipt carries. There is no second setter (§3.11).
4. **S0b contract.**
   - COMPLETE mode is the unchanged stage-1 enumerator, so the stage-1 oracles hold.
   - REPLAYING mode serves a position-bounded index only inside `_consume`.
   - An UNTRUSTED state is added (§3.8).
5. **Completion v2 E2 rows** now cover:
   - QUERY-origin all-H1 debts, self-completed in Q's own FULL;
   - ADOPT and TWO_STABLE_READS, by a stable pair of QUERY reads;
   - and the stage takes at most one second in-stage read per key (§3.7, §3.12).
6. **Every QUERY STEP is re-derived** by a new `check_primary_query_step` in `_check_journal_binding` (§3.5).
7. **QUERY FULL post-commit is mandatory incremental**, through trust extension (§3.10).
8. **Census keeps FOUR values.** `unresolved` excludes exactly the eligible query-reconciled working set. The READY witness sits in Claude's own registry and is retired at the first S9 admission (§3.15).
9. **No twin borrowing.**
   - A PRIMARY twin keeps its own DUPLICATE row.
   - A non-PRIMARY twin needs its own consumption row (Q-C).
   - Every skipped ordinal needs its own receipt (§4.2, §4.8).
10. **SUBMIT typed stop and pre-send fence ship in the same slice** (§4.4).
11. **One lending per host**, ended by a Writer FIFO barrier. A strong write-once issuance record answers the returned-capture correction (§4.5, §4.6).
12. **Re-open only under Q4a. Root's begin_stage exclusion is a named dependency.** M5-7 is re-derived (§9).
13. **Slices reordered** so that each test runs on its own frozen source. S2 and S3 are merged. S5 tests use existing producers. S7 and S8 come before S6a (§slices).

## 3. Decision 1: the durable E2 QUERY journal (Claude)

### 3.1 Key set and order
**The key set.** K is in the set when both hold:
- the dispatch is PRIMARY/PAPER/ORDER with state SENT;
- the order head is non-terminal, or some pending debt of K contains VERIFY_ORDER, FREEZE_ENTRY, ADOPT or TWO_STABLE_READS.

**Corruption.** Any of these four effects on a key that is not SENT is `NativePaperPrimaryCorruptionError`. CREATED and NOT_SENT keys are never read.

**Order.**
1. Keys with no verified QUERY.
2. Then ascending sequence of the key's latest verified QUERY.
3. Then the canonical dispatch-key order.

So a horizon-cut stage makes progress on the oldest key first.

**Where it is computed.** In the open census budget block, with `writer.check_read_budget()` per dispatch and per debt.

### 3.2 The single read path (Q5 decided: RECEIVER role in the ONE PPS boundary)
**Claude supplies `_PrimaryReadLoan` in PFS.** It is frozen, slots, weakref_slot, eq=False. Fields:
- `role`: Literal["RECEIVER"];
- weak references to `source`, `runtime`, `lifecycle`, `key` (the `_PrimaryStageKey`), `task`, `repository` and `paper`;
- `venue`;
- `declaration`: the exact `_NATIVE_FLAT_VENUE_DECLARATION` object;
- `venue_inputs`: the exact tuple from `binding.venue_inputs`;
- `method`: Literal["order_by_client_id"];
- `instrument` and `client_id`: the only allowed arguments;
- `deadline_ns`: fixed, equal to the key bound;
- `root_before`: `repository._capture_root()` identity;
- `machine_before`: the `machine_snapshot()` identity;
- `served_before`: chain.latest of the scope from the key plan.

**Issuance and lifetime.**
- The loan is issued synchronously by the per-key task, only while the lifecycle is OPEN, the key record is READING and now < bound.
- It is registered in `_PRIMARY_READ_LOANS: WeakKeyDictionary[_PrimaryReadLoan, witness]` and held strongly by the key record.
- It is retired synchronously in the task's finally.
- At most one live loan per key record, and at most one per lifecycle (`verify` is sequential).

**Claude accessors.** These are PFS methods, so they also appear in ports[3]. Each is pinned in `_economic_originals`. Each authenticates by `type()` first, then by issuer witness identity, before any field read.
- `primary_read_loan(self, venue) -> _PrimaryReadLoan | None`. Event loop only. It returns the loan only when `asyncio.current_task()` is the live key task of this binding's OPEN lifecycle and `venue is loan.venue`. Otherwise it returns None, so the protection arm is unchanged.
- `primary_read_loan_current(self, loan) -> None`. Event loop. It requires:
  - the witness;
  - a key that is not revoked;
  - `origin.clock.monotonic_ns() < loan.deadline_ns`;
  - root and machine identity equal to `*_before`;
  - venue declaration and inputs identical.

  Otherwise it raises NativePaperFinancialUnavailableError PAPER_PRIMARY_READ_LOAN_CHANGED or PAPER_PRIMARY_READ_LOAN_EXPIRED. Root calls it before and after the read.
- `primary_read_loan_writer_check(self, loan, writer) -> Callable[[], None]`. Writer thread, never `asyncio.current_task()`.
  - It requires the witness, key state READING (read under the key record's `threading.Lock`), an owned writer, and no active transaction.
  - It returns `_economic_store_method(paper, "_primary_read_check")(paper, writer, loan.deadline_ns)`.
  - Root wraps the Writer callback of `query_latest`/`query_install` in ONE `writer.read_budget(check)`. No budget is active in that Writer job, so nothing is nested.
- `primary_read_loan_result(self, loan, result) -> None`. Event loop, write-once. Root's `_read` hands over the raw VenueResult before returning it, so the stage can classify a None from `query_order` exactly.

**Root's hunk R-PPS-1 (named dependency).** In the RECEIVER branch of the one `_read` (PPS:1321-1344):
- one active read;
- `min(deadline, loan.deadline_ns)`;
- a DATA allowlist {order_by_client_id} with exact `(instrument, client_id)`;
- `query_current` returns the RECEIVER loan for the current task;
- `query_latest`/`query_install` apply `primary_read_loan_current` before and after, and the single budget;
- plus `receiver_reads(source, loan) -> object`, the reads object passed to the original `tools.query_order`.

**Root's hunk R-PPS-2.** The begin_stage exclusion, through Claude's `primary_stage_active(self) -> bool`.

**Interim, adding no authority.** Until R-PPS-1 lands:
- the per-key task issues no loan and performs no venue read;
- every key is HELD QUERY_READ_PATH_PENDING, with zero reads and zero writes;
- the stage never sets `binding.task`;
- `latest`/`install`/`market_operation_clock` are untouched.

Mutant: a stage that sets `binding.task` goes RED.

### 3.3 Clock and boot (Q1b)
- **Venue clock.** The venue's own fallback, `market.capture_clock()` (M6-1). M-CLOCK must show it is capturable between calibrate and `restore_startup_risk` on the genuine Service start.
- **Evidence clock.** `query_order` gets the Source origin's registered clock (`_CHECK_SOURCE(self).clock`). So `observed_mono_ns` is the actual post-read instant of the current boot (tools:930-932), not a frozen pre-read cut.
- **Identity check.** M-CLOCK also asserts identity between that clock and the clock of the records owner's engine. If they differ, S7 uses the records-owner clock.
- **Boot.**
  - `observed_boot_id` is captured at loan issuance through ORD `native_query_boot(records) -> str`. It reads the registered engine through the original slot after the ORD:780 equality `engine._boot_id == owner.state.boot_id`.
  - It is rechecked synchronously before capture and before commit.
  - The original TX2 boot stays a separate dispatch fact.
  - No Saved UTC or event_time is ever converted to monotonic time.

### 3.4 Classification of a read (exact type and producer boundary; no message matching)
| Producer | Class |
|---|---|
| `NativePaperPrimaryReadDeadlineError` from any stage budget (open census, key plan, Root's single RECEIVER budget) | READ_UNAVAILABLE (HELD, retryable, zero writes). The stage stops: remaining keys get READ_UNAVAILABLE with zero reads, and finish returns HELD with census_fresh=False. |
| Synchronous horizon checks (before admission, before loan issuance, after the read, before capture, before commit) | HORIZON_NOT_SENT (retryable) |
| `query_order` returns None and the handed-over result is NOT_SENT `paper:deadline` (reachable: the venue lock wait sits inside the read) | HORIZON_NOT_SENT |
| None with STATE_CONFLICT not-found (V:1297-1304) | HELD QUERY_NOT_FOUND (§3.14) |
| Any other non-ACCEPTED result | HELD QUERY_NO_NATIVE_FACTS |
| ToolError E14_*; E2 ValueError; V `_install`/`_genesis` ValueError; adapters/paper/state.py ValueError | Corruption |
| Root RECEIVER refusals; loan accessor refusals; other NativePaperFinancialUnavailableError or RepositoryConflictError | Stage error (FAULTED) |

### 3.5 QUERY H1 lifecycle and the STEP replay gate (NP)
**Lifecycle.** `_primary_query_lifecycle(ledger, record, previous, evidence, served, origin)` is as in R5:
- `apply_evidence`, then `_primary_reservation` with the fill-prefix check of NP:1306-1307;
- the evidence must be QUERY with no event and a VenueOrder snapshot;
- delta > 0: one H1 Fill from the served own fills;
- delta == 0: `fills_json == []`;
- then `_primary_observed_terminal` with `{disposition: APPLIED}`.

**`prepare_native_paper_query(...) -> PaperObservedCalculation`** always returns `applied=True` (NP:1446-1449). So every QUERY is a durable row.

**New: `PaperRiskGraph.check_primary_query_step(dispatch, old_order, evidence, origin_json, risk_json) -> None` (NP).**
- It re-runs `_primary_query_lifecycle` on the replayed old order, the stored evidence and the origin.
- It requires the stored STEP to equal the derived STEP, or to be absent exactly when the lifecycle has none.
- It is wired as a query arm in RISK `_check_journal_binding`, before the LocalEvidence fallthrough (RISK:1858). So it runs on `publish_pending` (via `_check_risk`) and on replay `verify` (via `_advance_risk`, RISK:1895-1896).
- Mutants: a STEP from another lifecycle, and a STEP present when the lifecycle has none. Both go RED.

### 3.6 QUERY origin v1 (`trader.native-paper-primary-query.v1`)
**Fields:**
- format, head_publication_id;
- served_event_id, served_audit_sequence, served_sequence, served_revision, served_transition_sha256;
- dispatch_json, evidence_json, effects_json, fills_json;
- projection;
- **observed_boot_id**: BOOT grammar; equals the registered engine boot at publication.

**Replay checks:**
- (a) Field identity with chain.latest at this replay position. Use `_Revision.sha256` if M-SHA proves it equals `sha256(encode_transition(saved.transition))`; otherwise one `encode_transition` per row (an M-COST item).
- (b) `check_primary_core_projection(served)`.
- (c) The whole stored VenueResult equals the projection of the LAST own row (M-PROJ).
- (d) `effects_json` equals `apply_evidence` at this position.
- (e) `fills_json` is re-derived and disjoint from the consumed-fill index.
- (f) The canonical origin, audit and source row verify as stored. The boot is never re-derived from the current boot at historical replay (Q1b).

**Debt identity.** A QUERY debt is `(Q.event_id, K, served_sequence, 0)`, unique per Q.

**Closed tables.** Each gets an absent-row or donor refusal control:
- the RISK origin validator arm;
- the `_check_journal_binding` query arm;
- the STORE journal dispatch arm for `_NativePaperQueryInput` (STORE:1756);
- `_NATIVE_PAPER_JOURNAL_ORIGINALS` (NP:5356) gains `commit_primary_query_async`;
- `_check_native_paper_journal` and `_finish_native_paper_journal` type arms (NP:5270-5332);
- the NP issuer rows (§7).

The calculation type `PaperObservedCalculation` is reused, so no calculation-type gate changes. A mechanical grep census runs before the S6a freeze.

### 3.7 Completion grammar v2 (one grammar for E2 and Q2)
**Kind selection.**
- V1 = an observed.v1 debt whose every row is H1. These rows are byte-identical to stage 1.
- V2 = every other debt: observed.v1 with any non-H1 row, and every query.v1 debt.
- At most one completion per debt across V1 and V2.

**Kind constants.** `PAPER_PRIMARY_EFFECT_COMPLETION_V2` is both the kind and the action. The audit owner is `(V2, "PAPER", "paper.risk", "paper.db", "SYSTEM", None)`. Each reader dispatches by outbox kind.

| Effect | Rule | Discharged when |
|---|---|---|
| RELEASE_UNFILLED, RELEASE_RESERVATION, KEEP_RESERVATION | H1_TERMINAL_IN_PUBLICATION / H1_UNKNOWN_IN_PUBLICATION | The stage-1 rules (RISK:1088-1163), applied to the debt's own publication, for both origin formats. |
| VERIFY_ORDER | E2_QUERY_JOURNAL {query_publication_id} | All of: a verified QUERY Q of the same key; Q.sequence > debt.sequence; Q is not the debt; Q's own effects contain none of VERIFY_ORDER, FREEZE_ENTRY, INCIDENT, ADOPT, TWO_STABLE_READS, CHECK_EXCESS. |
| FREEZE_ENTRY | E2_QUERY_RESOLVED {query_publication_id} | The same Q conditions, and Q's resulting state is not UNKNOWN. |
| ADOPT and TWO_STABLE_READS (always together) | E2_QUERY_STABLE {first_query_id, second_query_id} | All of: two verified QUERY rows Qa < Qb of the key, with debt.sequence <= Qa.sequence (Qa may be the debt row itself); their whole VenueOrder snapshots are canonical-byte equal; the resulting machine orders are equal on state, cumulative_quantity, order_id and pending_op; Qb's own effects are empty; the resulting state is not UNKNOWN. |
| PROTECT_FILL | PROTECTION_CHECKPOINT_VERIFIED / PROTECTION_CHECKPOINT_FLAT {checkpoint_event_id, saved_event_id} | The same original checkpoint FULL, and Root's `check_checkpoint_closure` passes (§5). |
| INCIDENT, CHECK_EXCESS, QUARANTINE_ENTRY, CLOCK_RESYNC, INTENT_FAILED, HOLD_SYMBOL_LOCK | none | Never: EXECUTOR_UNAVAILABLE. |

**Pure functions (RISK):**
- `derive_primary_effect_completion_v2(event_id, audit_sequence, value, *, queries, protection)`. It parses the debt origin by format and raises `PaperPrimaryEffectRefusedError` for the first undischarged effect.
- `check_primary_effect_completion_v2(row, debt, audit_anchor, audit_payload, *, queries, protection, head_sequence)`.
- Stage-1 `derive_primary_effect_completion` and `check_primary_effect_completion` are unchanged.

**Write rules.**
- (1) **QUERY FULL of Q.** After `publish_pending` returns Q's id, `_complete_primary_effects_with_query` writes one completion (V1 or V2) for each pending debt of K whose effects are ALL discharged by Q and by earlier verified QUERY rows. This includes Q's own all-H1 debt (self-completion).
  - The v2 writer is given `pending_head = Q` (the risk row just appended in this FULL). It verifies that Q is the last risk publication appended in this FULL.
  - It uses `head_sequence = Q.sequence` for Q's own debt.
  - It never calls `check_complete` after the STEP appends; that would refuse (RISK:2270-2275).
  - A debt that still holds PROTECT_FILL stays pending.
- (2) **Root's checkpoint FULL**, through the §5 hook.

**Stage-1 receiver routing.** paper_primary_effects.py:67-77 routes by `journal.primary_debt_format(writer, publication_id)`. observed.v1 debts are unchanged. query.v1 debts are skipped and counted in `deferred`, so it never raises on a QUERY debt.

**Enumerator.** `primary_effects_pending` (COMPLETE mode) lists query.v1 debts too, from S6a on.

### 3.8 S0b: replay-position bound (one consistent contract)
**COMPLETE: no `_consume` frame active.**
- `primary_effects_pending` IS the stage-1 enumerator, with unchanged semantics. It re-reads every debt publication up to head and every V1 completion row (V2 from S6a) on the caller's Writer, re-verifies each with the shared pure check against the current head, and raises on any unverifiable row.
- Pending rows of a caller FULL are visible and vanish on ROLLBACK, because they are database rows, not cache.
- Stage-1 oracles 228, 253, 258, 259 and 564-580 (called at 641-643) stay GREEN unchanged.

**REPLAYING(s): only inside `STORE._consume`.**
- `_consume` sets the guard `_consuming_sequence = event.sequence` per event, in try/finally.
- In this state, `primary_effects_pending` serves the replay index only: debts and completions consumed at sequence < s.
- So a historical checkpoint replayed at s never meets a completion of a later debt (the hazard at RISK:1249-1250).

**UNTRUSTED.**
- Set when any exception leaves `_consume`. Cleared only by `reset_replay`.
- Serving under the guard while UNTRUSTED raises RepositoryConflictError PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED.
- It is defence against a future direct `_consume` caller: `_sync` after a failure already runs a full replay with reset.

**Index maintenance.**
- The risk-event branch mints debts after `verify`.
- A new V1-completion branch verifies with the shared pure check at that position. V2 and consumption branches come in later slices.
- Each branch computes into locals and applies after its last checkpoint, so a refusal mid-row leaves no partial index state.

**Controls and cost.**
- Equivalence control: at every replay position, index == stage-1 enumerator over rows with seq < s.
- COMPLETE stays O(history) per call, as today; this is an M-COST item.

### 3.9 Custody and the disposition cell
Unchanged from R5 §2.6, plus `observed_boot_id` in `_NativePaperQueryInput`.
- **Strong owners.** Receiver, lifecycle and key record.
- **Disposition cell.** `_QueryDisposition`, strong, registered in `_QUERY_DISPOSITIONS[capture]`. It is created before `_publish`, written by the Writer callback, read after reap through `native_paper_query_disposition(capture)`, and released in the key task's finally.

### 3.10 Owner method and the Store FULL
`NP.commit_primary_query_async(capture) -> bool` mirrors NP:4038-4101. It refuses the expired pre-queue horizon before any work exists.

`STORE._publish_native_primary_query(work, captured)` runs in order:

1. **Pre-FULL, under `read_budget(stage_check)`:**
   - `_sync`;
   - capture fingerprint F0 and trust object T0;
   - machine;
   - `capture_source == captured.source_before`;
   - served Saved `is` chain.latest;
   - boot recheck;
   - prepare;
   - derive the completions.
2. **FULL.** The first statement is ENTERED. Then:
   - the budgeted recheck block (fingerprint, capture, `_check_primary_query`, completion re-derivation);
   - `append_records_pending`;
   - `publish_pending(query_served=..., read_check=stage_check)`;
   - the completion appends;
   - `preview_machine`;
   - BODY_DONE, the last statement.

   An inner try keeps the body exception object.
3. **COMMITTED** is the first statement after a normal exit.
4. **Mandatory trust extension** (the STORE:1716-1728 pattern). If `self._trust is T0`, T0 is for this writer, `T0.fingerprint == F0` and data_version is unchanged, set `self._trust = _Trust(writer, after)`. Otherwise set `None`. The fallback is a full replay under the same budget, which may expire and become CommittedThenRefused.
5. `with read_budget(stage_check): _sync; source = journal.capture_source(writer, cut)`. Any exception is kept as `post_error`, with `source = None`.
6. Issue the receipt with `source`, set `work._physical_commit`, mark RECEIPT, and account (§3.11). This happens whatever step 5 did.
7. If `post_error` is set, raise it. That is CommittedThenRefused.

ROLLED_BACK is set only when all hold:
- the error `is` the recorded body exception;
- `transaction_active` is False;
- the markers are exactly (ENTERED,).

### 3.11 RAM source accounting: one installer (Q4b)
**Receipt slot.** `NativePaperJournalPhysicalCommit` (NP:1703) and `NativePaperSystemCommitReceipt` (NP:1774) gain a keyword slot `source: NativePaperSourceV2 | None`. It is set only by the Store issuer.

**Post-commit reorder in every Store FULL path** (TX2/O2 STORE:1858-1875, observed 1960-1981, SYSTEM 2095-2117, QUERY):
1. COMMIT;
2. `_trust` handling as today (extension only for QUERY);
3. `_sync`;
4. `capture_source`;
5. issue the receipt with the source;
6. account;
7. re-raise a post-commit error.

The existing `_sync` only moves before issuance. Added cost: one `capture_source` (`graph.ledger` + dump, RISK:2150-2151) per FULL, measured in M-COST.

**The installer, `_account_journal_physical` (NP:3800-3869).** All existing joins are kept.
1. It verifies the source through the existing `capture.backend.verify_physical(work, receipt)`, extended to require that `receipt.source` is the Store-registered capture for this work (or None only with a registered post-commit error).
2. Under `self._publication` it requires `source.risk_publication_id == receipt.machine.publication_id`. This holds structurally: the machine publication is the risk event (STORE:1483-1489), and `_sync` runs in the same Writer turn.
3. It then installs `_source` together with root, digest and machine.
4. Further equalities (audit head, ledger) are added only where M-SRC measures them on all five producers.

**Missing source.** `source=None` leaves `_source` unchanged and the error propagates (retirement). A retired runtime has no `_source` consumer.

**Setter census.** `_source` is assigned only at NP:3448, NP:3788 and inside `_account_journal_physical`.

**TX1.** `_account_physical` (TX1) still assigns no source; Root's ACK names only `_account_journal_physical`. The stale window between TX1 and its own TX2/O2 lies inside one live economic operation, which the S9 fences refuse (PFS:4040-4061). Control C-SRC-TX1.

**Post-S9 restore.** M6-14 is closed: after every JOURNAL or SYSTEM FULL, `_source == capture_source`, so the post-S9 `restore_operating_state` join at STORE:1235 is current.

### 3.12 Outcomes and the bounded second read
- **ACKED + QUERY NEW.**
  - Effects are (). A durable row is written.
  - VERIFY debts of K are closed by E2_QUERY_JOURNAL in the same FULL.
  - VERIFIED.
- **Resting order, or a later restart with a lower boot clock.**
  - The watermark keeps the record (EM:318-320).
  - Still applied=True, so a durable row is written.
  - VERIFIED.
- **SENT non-terminal, then Q is CANCELED or EXPIRED with 0 executed.**
  - Q effects = (RELEASE_UNFILLED).
  - Q's own debt is self-completed in the same FULL by V2 H1_TERMINAL_IN_PUBLICATION.
  - Older VERIFY is closed by E2_QUERY_JOURNAL(Q).
  - VERIFIED, terminal, zero debt.
- **Terminal head + agreeing Q.** VERIFY is discharged. RELEASE_* are closed by H1 in their own debt.
- **Conflicting terminal Q.** INCIDENT gives HELD EXECUTOR_UNAVAILABLE.
- **Uncertain episode.** Debt D0 = (FREEZE, KEEP, VERIFY) from a STREAM or QUERY conflict.
  1. Qa resolves UNKNOWN with effects (ADOPT, TWO_STABLE_READS[, RELEASE_UNFILLED]).
  2. The same key task performs exactly one second read Qb (a fresh loan, the same bound).
  3. If Qb's snapshot equals Qa's, Qb's FULL writes:
     - D0's completion: FREEZE by E2_QUERY_RESOLVED(Qb), VERIFY by E2_QUERY_JOURNAL(Qb), KEEP by H1_UNKNOWN in D0;
     - Qa's completion: ADOPT and TWO_STABLE_READS by E2_QUERY_STABLE(Qa, Qb), plus H1 rows.

     The key is VERIFIED.
  4. If they differ, Qb is journaled and the key is HELD QUERY_UNSTABLE (retryable at the next restart).
  5. A WORKING resolution keeps reservation phase UNKNOWN (RR:197-209 is sticky until terminal). A terminal resolution clears it, because terminal precedes UNKNOWN in RR:201-207. So finish returns HELD RESERVATION_PHASE_UNKNOWN until Root's Q-B.
- **Q re-requests VERIFY (EM:637-639).** The same second-read rule applies. If it is still unresolved: HELD QUERY_VERIFY_UNRESOLVED (retryable).
- **Second-read limit.** The second read is taken only when Q's own effects are a subset of {VERIFY_ORDER, ADOPT, TWO_STABLE_READS} plus H1. That makes at most two QUERY FULLs per key per stage open.
- **QUERY FILLED (delta > 0).** HELD QUERY_PROTECTION_FORMAT_PENDING, decided before any work (§3.13), until Root's Q1b parser and S6b.
- **Not found.** §3.14.

**Growth bound.** At most 2 QUERY rows per working key per stage open, plus completions. The post-commit `_sync` is incremental, so the per-key cost is O(new rows + ledger), not O(history). History grows linearly with restarts × working keys; its constructor-replay cost is decision 5's (M-CTOR growth control).

### 3.13 Interim QUERY-learned PROTECT_FILL refusal (before work)
As R5 §2.10:
- a Source-side pure `apply_evidence` runs on the read evidence;
- if the effects contain PROTECT_FILL, the key is HELD QUERY_PROTECTION_FORMAT_PENDING;
- zero writes, no work, `runtime._retired` stays False, `_works` stays empty.

### 3.14 Not found (S-ABS, designed; the read allowlist and origin need Root)
**What E2 needs.** E2 absence needs AbsenceFacts (EM:293-303): two not-found order reads, open orders, all orders since, trades and position. That is six reads over five methods. Root's RECEIVER allowlist is `order_by_client_id` only.

**S-ABS design (Claude):**
- The RECEIVER allowlist is extended to exactly {order_by_client_id ×2, working_orders, orders_since, fills_since, position}.
- AbsenceFacts are built from the original results.
- `apply_evidence` runs through the genuine E2 path.
- A closed origin `trader.native-paper-primary-absence.v1` is added. Fields: format, head_publication_id, served identity, dispatch_json, absence_json (all six ReadObservations), effects_json, observed_boot_id, projection.
- Replay re-runs `apply_evidence` and checks each of the six results against the served Saved projection.

This needs Root (allowlist and origin, decision 2), so it is asked as Q-D.

**Interim:** HELD QUERY_NOT_FOUND (not retryable), zero writes. The reservation stays DISPATCHED (conservative).

### 3.15 Q3 producer: eligibility inside the FOUR-value census
**Signatures keep four values** (decision 4; Root's plan: "Use the existing four-item census"):
- `_read_native_operating_recovery(writer, history, repository, *, deadline_ns, working_queries=())`;
- `_check_native_operating_recovery(..., *, protection, working_queries=())`.

**One helper, `_working_eligible`, used by both readers.** K is left out of `unresolved` iff ALL hold:
1. `(K, q)` is in `working_queries`.
2. Dispatch SENT; order ACKED or PARTIALLY_FILLED; pending_op NONE.
3. `verified_query(K)` is Q with `Q.event_id == q`, and `machine.orders[K] == Q.order_json` (no later JOURNAL touched K).
4. Q's served identity equals the current chain.latest identity.
5. The last own Saved native order is NEW or PARTIALLY_FILLED, with executed quantity == cumulative_quantity.
6. No pending debt of K.
7. Q's effects have no VERIFY, FREEZE, INCIDENT, ADOPT or TWO_STABLE_READS.
8. `Q.observed_boot_id` == the current registered boot.
9. K's reservation item phase is DISPATCHED (bound, no UNKNOWN or conflict).

Every other non-terminal order stays unresolved.

**The contract for Root's consumer.** A non-terminal PRIMARY order absent from `unresolved` is exactly a query-reconciled working order. Root re-derives its own joins: Saved native order, reservation, working entry, margin. This is Root's plan item "Replace BOTH paper.py nonterminal->unresolved predicates only for the exact query-reconciled working set". This contract is asked as Q-E.

**The witness.**
- The first admitted S9 entry moves `READY.queries` into its own Claude registry witness (the `binding.operating_cuts[cut]` value tuple and the initial-state cut witness), in the same synchronous block that sets `s9_started`. It retires the lifecycle's READY witness there.
- Later S9 entries pass `()`.
- The PFS twin call (PFS:4419-4428) passes `working_queries` from that witness, so no Root observation field is needed (M6-13).

**Ordering.** nf:240-246 still refuses every non-terminal order until Root's consumer lands (M5-13). So the producer weakens nothing.

## 4. Decision 2 and Q7: MARKET reception, receipts, lending and the cursor

### 4.1 Host amendment (Q1a ACKed)
- The closed host table {SUBMIT_ORDER, MARKET} replaces the literal at RISK:1733. The SUBMIT branch is byte-identical.
- The MARKET clause requires all of:
  - reply_kind NONE;
  - reply_json `null`;
  - operation_id prefix `MARKET:` (V:714);
  - `observed_saved.sequence <= economic_saved.sequence`.
- v1 bytes are unchanged.
- Unknown host, future Saved, missing receipt, duplicate fill and cursor jump remain refused.

### 4.2 Delivery receipts: every ordinal its own (no borrowing)
**The index.** `_consumed_deliveries[(scope, transition_event_id, ordinal)] = PaperDeliveryReceipt`. It is built from:
- every verified PRIMARY_OBSERVED row, both APPLIED and DUPLICATE (each ordinal has its own row);
- PROTECTION_CONSUMED rows (§5.3).

**Refusals for any observed row, under any host:** DELIVERY_ALREADY_CONSUMED and FILL_ALREADY_CONSUMED. S6b adds DELIVERY_COVERED_BY_QUERY.

**Skip amendment.** This is an explicit change to RISK:1787-1788 and 1811-1815. A skipped non-Account delivery is accepted iff:
- it has its OWN receipt with row_sequence lower than the current row's; or
- (S6b only) it is a QUERY-covered OrderEvent whose trade is in Q's `fills_json` or already consumed.

There is no twin rule and no other skip.

### 4.3 MARKET reception owner (PFS)
As R5 §3.3:
- `_MarketReception` is registered in `economic.operations`/`issued` before its first await.
- Host authentication is the market op's `verify_economic_commit` tuple, captured in `_run_market` after `venue.refresh()` and before `_retire_market` (PFS:1188-1199).
- `_PrimaryCompletion.operation` becomes the closed union `_EconomicOperation | _MarketReception`, with type arms.
- Host recheck after admission and lock: the risk head is still the market op's ECONOMIC publication, and `_financial_saved is market_saved`. Otherwise, and also for the post-op gap: DATA NOT_RECEIVED_HOST_MOVED (no write, no failures entry, cursor unchanged).
- `refresh_market` returns `PaperMarketRefresh`. Its 12 test sites migrate in the same slice.

### 4.4 SUBMIT host: typed stop and pre-send fence in the SAME slice
**Typed stop.** SUBMIT reception skips own-receipted deliveries. At the first unreceipted AlgoEvent or non-PRIMARY OrderEvent it:
- closes the generator before that batch's ACK;
- records `PaperMarketCursorDebt(host="SUBMIT")` as DATA.

Today this case raises at PFS:2172 and 2322 and goes into `failures` (PFS:2512-2520).

**Pre-send fence, same slice.** Under admission and `venue._lock`, before TX1 of every PRIMARY SUBMIT:
- `_economic_store_method(paper, "_native_submit_cursor_debt")(paper, writer, scope)` reads the window (cursor plus events after it) and its receipts;
- any unreceipted delivery that is not Account and not PRIMARY gives NOT_SENT `PAPER_PRIMARY_SUBMIT_CURSOR_DEBT`, before any write or send;
- the fence is derived from durable rows, so it holds after a restart.

PAPER_PRIMARY_MISSING_OBSERVATION_DEBT (PFS:2335) is raised only when there is no typed stop.

**Liveness is never worse than S0h.** Today the failures entry blocks every later admission, refresh_market included (PFS:1028, 1568, 1718). With the fence, only SUBMIT is refused, and refresh_market can lend (S-P7) and clear the debt. Before S-P7 the debt persists, fail-closed.

### 4.5 Lending: one lending per host (Q7; S-P7)
**Rules.** Only a MARKET host lends, and only its FIRST unreceipted non-PRIMARY delivery (M6-4).

**Steps:**
1. Close the generator before that batch's ACK.
2. `_economic_barrier`.
3. `resources.aclose()`, which releases admission and `venue._lock`.
4. Issuance record ISSUED → LENT, under its lock.
5. `await runtime.require_native_protection().receive_market(captured)` (RT:312), inside the owned host task. Claude never cancels it; caller cancellation is shielded by the existing owned-task pattern (PFS:1068-1070).
6. After return OR raise: a Writer FIFO barrier, `await paper.owner.run(lambda w: _economic_barrier(paper, w))` (M6-2). It proves that every Writer job submitted during the loan has finished.
7. LENT → RETURNED (or REVOKED on error or cancellation), under the lock. Pop `_PRIMARY_RECEPTIONS[captured]` and retire the host completion.
8. A raise is re-raised as the SAME object after steps 6 and 7 (lesson 37).

**The host then ENDS.** `refresh_market` returns `PaperMarketRefresh(host=LENT_HOST_ENDED, lent=1, cursor_debt=remaining)`. The next round is the next `refresh_market` call, a new host (V:693-730). It resumes mid-Saved through the own-receipt skip amendment.

**Root contract R-PROD-1.** `receive_market` returns or raises only after every task it created has finished. Any later Writer job that names the capture sees RETURNED.

### 4.6 Issuance record and the returned-capture predicate (the 19:58 correction)
**The record.** `_ReceptionIssuance` (slots) holds:
- `witness`: the same tuple as `_PRIMARY_RECEPTIONS` at issue;
- `lock`: a `threading.Lock`;
- `state`: one of ISSUED, LENT, RETURNED, REVOKED, EXPIRED. Transitions are write-once: ISSUED→LENT→{RETURNED, REVOKED}, and ISSUED→{EXPIRED, REVOKED}.

**The registry.** `_RECEPTION_ISSUANCE: WeakKeyDictionary[_PrimaryReception, _ReceptionIssuance]`. It is set in `primary_event_received` next to PFS:2072-2078 and never popped; it dies with the object.

**Accessors (PFS).** All are thread-safe, never call `asyncio.current_task()` and never grant anything. Each checks `type(captured) is _PrimaryReception` and does the identity lookup BEFORE any field read.
- `protection_delivery_lent(self, captured) -> bool`. True iff the state is LENT. False for a genuine RETURNED, REVOKED or EXPIRED capture. A forged or unissued object raises NativePaperFinancialUnavailableError PAPER_PROTECTION_DELIVERY_UNISSUED.
- `protection_delivery_data(self, captured) -> NativePaperProtectionDelivery`. Immutable DATA (scope, saved, transition_event_id, event_ordinal, event, received_event_json, deadline_ns) for ANY genuinely issued state. It never raises for a retired capture.
- `protection_checkpoint_delivery(self, captured, writer)`. A shim to Root's PPS terminal accessor `_protection_operation("checkpoint_delivery")` (R-PPS-3). It returns `ProtectionCheckpointDeliveryData | None`.

**Result.** For a genuinely returned capture, Root's candidate (SPP@6a6d:960-962) returns None. The late checkpoint and its completion commit, with no consumption.

**Why there is no torn read.** A Writer job submitted during the loan always runs before the FIFO barrier, so it sees LENT throughout. A job submitted after the barrier sees RETURNED.

### 4.7 Cursor accounting
**Window receipts.** `_NativePaperEventWindow` (STORE:374-382) gains `receipts`. They are read in the same Writer turn as `batches` and covered by `_native_event_window_bytes` (STORE:419).

**A delivery is accounted iff:**
- it is an AccountEvent; or
- it is a PRIMARY OrderEvent journaled this round (an APPLIED or DUPLICATE row); or
- it has its OWN receipt with matching `event_data_sha256`. A PROTECTION_CONSUMED receipt counts only for an AlgoEvent or a non-PRIMARY OrderEvent.

**ACK.** `primary_batch_completed` (PFS:2086-2106) ACKs only a fully accounted Saved. Otherwise the round stops before the ACK with `PaperMarketCursorDebt`. There is no jump.

### 4.8 Duplicate deliveries
- **PRIMARY twin.** It gets its own DUPLICATE observed row (the existing contract). No change.
- **Non-PRIMARY twin (EVENT_DUPLICATE, V:603-604).** It is lent by a later host like any other delivery, and it needs its OWN PROTECTION_CONSUMED row. That row needs a checkpoint FULL from Root's receiver for the repeated delivery. Root's repeated-child Desk path is still open: Q7-DESK-TERMINAL-01. This is asked as Q-C.
- **Interim:** typed cursor debt, fail-closed.

### 4.9 Crash windows
- **Mid-batch crash.** Own receipts and DUPLICATE rows are skipped on re-delivery.
- **Crash after a MARKET or SUBMIT FULL with an un-received fill.** The stage QUERY sees delta > 0, so the key is HELD QUERY_PROTECTION_FORMAT_PENDING until Q1b and S6b. This is an expected HELD, not a recovery claim.

### 4.10 Driver
`refresh_market` has no production caller (M4-18), and watching the Hub belongs to the production caller (M6-12).
- Claude exposes `NativePaperService.refresh_market_once(deadline_ns) -> PaperMarketRefresh`.
- Scheduling it is Root's app.py wiring (R-APP-2), asked as Q-F.
- Without it, cursor debt persists: fail-closed, with SUBMIT refused by the fence.

## 5. Q2: the in-FULL checkpoint hook (Claude), and codecs

### 5.1 Hook
**Signature.** `PaperRepository._finish_native_protection_checkpoint_pending(self, writer, checkpoint_event_id: str, captured: object) -> None`.

**Call path.** Root reaches it ONLY through `_NATIVE_PROTECTION_CHECKPOINT_FINISH`, a defining capture at STORE EOF next to STORE:4057-4058. It requires:
- `type(paper) is PaperRepository`;
- the class slot still holds that function;
- no instance shadow.

Otherwise: RepositoryError PAPER_PROTECTION_FINISH_ORIGINAL_REQUIRED.

Root calls it inside the SAME `writer.transaction()`, after `event_id = outbox_pending(...)` (SPP:538, M5-11) and after its budget block has closed (SPP:529-531). It never commits, syncs, touches `_trust`, ACKs or returns a verdict.

**Algorithm:**
1. **Fences.** `_verify_native_owner`; a transaction is active and the writer is owned; `_NATIVE_FLAT_PORTS_CANONICAL(ports)`; `type(checkpoint_event_id) is str`.
2. **Budget block 1.** The deadline is `dict(tuple.__getitem__(ports, 3))["protection_checkpoint_read_deadline"]`, checked with the pinned SPP read check.
   - Re-read the row (RISK:1475-1482). Require: PAPER_PROTECTION_CHECKPOINT_V1; it is the outbox tail; its sequence is after `paper._after`; the audit payload equals the row; and `require_protection_checkpoint(source, captured, writer) == row.payload`.
   - Call Root's `checkpoint_completion_candidate` (SPP@6a6d:787) and validate its exact type and fields.
   - Select exactly ONE pending debt through `primary_effects_pending` (COMPLETE mode, which includes this FULL's rows) with the closure's `(publication_id, event_ordinal)`, its dispatch_key and a PROTECT_FILL effect.
   - `queries = journal.verified_queries(writer, key)`.
   - `derive_primary_effect_completion_v2(..., queries=queries, protection=PaperProtectionDischarge(rule, row, saved))`. A PaperPrimaryEffectRefusedError means no completion.
   - An existing equal completion means no write; a different one raises AuditIntegrityError.
3. **Budget block 2 (sequential).** `consumption = checkpoint_consumption_candidate(...)` (SPP@6a6d:950). If it is not None, recheck in this same Writer turn:
   - `protection_delivery_lent(consumption.delivery)`;
   - `protection_delivery_data(consumption.delivery)` equals the consumption's scope, transition_event_id, event_ordinal, received_event_json and deadline_ns;
   - no existing receipt for that ordinal;
   - every earlier non-Account ordinal of that Saved has its own receipt (contiguity).

   Any failure here is DATA: no consumption row. Only UNISSUED or forged objects, or changed durable rows, raise.
4. **Appends, outside any budget:** the completion (if any), then the consumption (if any). Both come after Root's checkpoint.
5. **Return None.** Root's post-commit budgeted `_sync` replays the new rows. A refusal there is committed-then-refused.

**Errors.**
- RepositoryError PAPER_PROTECTION_FINISH_ORIGINAL_REQUIRED.
- RepositoryConflictError PAPER_PROTECTION_FINISH_CALLER_FULL_REQUIRED, PAPER_PROTECTION_FINISH_CHECKPOINT_TAIL_REQUIRED, PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED.
- AuditIntegrityError PAPER_PROTECTION_FINISH_CHECKPOINT_ROW_CHANGED, PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED, PAPER_PROTECTION_DELIVERY_CONSUMED_CHANGED.
- Root's errors propagate.

**Measured consequence (M6-5).** A PROTECT_FILL debt from a STREAM fill also carries VERIFY. So it completes only when a verified later Q exists: at restart, through Root's Q4a pre-S9 protection checkpoint after the stage QUERY.

### 5.2 Codec v2 replay
The `_consume` V2 branch:
- resolves the checkpoint at exactly `row.sequence - 1` and `audit_sequence - 1` for a PROTECTION rule;
- resolves the QUERY rows from the index for E2 rules;
- resolves the Saved through the chain;
- calls Root's `check_checkpoint_closure` (SPP@6a6d:750);
- then calls `verify_completion_v2`.

RISK pins the literal "PAPER_PROTECTION_CHECKPOINT_V1" and checks it by equality against SPP:64.

### 5.3 Consumption codec v1
**Kinds.** `PAPER_PROTECTION_DELIVERY_CONSUMED_V1`, action `PAPER_PROTECTION_DELIVERY_CONSUMED`, format `trader.native-paper-protection-delivery-consumed.v1`.

**Fields:** scope, transition_event_id, event_ordinal, received_event_json, dispatch_json, trade_id, checkpoint_event_id, processing_saved_event_id.

**Replay:**
- the checkpoint is at -1, or at -2 when the middle row is a V2 completion naming it;
- Root's `check_delivery_consumption_owner` (SPP@6a6d:923);
- `verify_protection_delivery`, which records the PROTECTION_CONSUMED receipt.

## 6. Decision 3: horizon and classification
- **Horizon.** H is captured once at open. Each key's bound = min(caller, H). The synchronous checks are listed in §3.4. At now >= H there is no new work. A pre-queue refusal is matched by exact class, code and raising code object.
- **After work creation.** The owned key task calls `runtime._retire_primary_failure()` (RT:843-856). It awaits that shielded, then reads `_primary_physical_reaped()`.
- **Classification, read from the disposition cell:**
  1. RECEIPT or COMMITTED: CommittedThenRefused, never UNKNOWN, never replayed.
  2. Reaped with no in-body marker, or exactly (ENTERED, ROLLED_BACK): NotSent.
  3. Anything else: UNKNOWN. This includes BODY_DONE without COMMITTED: M6-11 shows no genuine COMMIT-time producer, and our markers cannot prove a COMMIT failure rolled back without a fresh read. This row is a labelled DATA classification test, like the ROLLBACK-error row.
- **Post-FULL currentness.** The existing refusal (RT:775) is kept.
- **Read-back.** A typed deadline gives VERIFIED with UNCONFIRMED.
- **finish.** If now < H it takes a fresh census; a typed deadline inside that census gives HELD with census_fresh=False (it is not FAULTED). Otherwise it does no read and returns HELD with census_fresh=False.
- **Cancellation.** As R5.

## 7. Decision 4: budget
**Check closure.**
- `PaperRepository._primary_read_check(writer, deadline_ns) -> Callable[[], None]` has the SPP:110-124 shape and uses `self.owner.clock`.
- It raises `NativePaperPrimaryReadDeadlineError(RepositoryConflictError)`, code PAPER_PRIMARY_PHYSICAL_READ_DEADLINE_EXPIRED. The class lives in `trader.store.repos.paper_risk` and is re-exported by paper_primary_effects.

**Budgets.** All are sequential; none is nested.
- open census: `native_flat_history(deadline_ns=H)` plus `_read_native_primary_stage`;
- per-key plan;
- Root's single RECEIVER budget;
- pre-FULL;
- in-FULL rechecks;
- post-commit `_sync` + `capture_source`;
- read-back;
- finish census.

The twin and both S9 readers are called outside any budget, and their Claude segments open their own. An outer wrap is the RED control (conn:673-676).

**`native_flat_history(self, *, deadline_ns: int | None = None)`.** None is byte-identical. An int puts `_sync` + `capture_source` under `read_budget(_primary_read_check)`.

**Checkpoints.** Each is measured to bite (lesson 46):
- `_consume` per event, and each new branch before its atomic apply;
- `_verify_mirrors`/`_verify_changed` per row;
- `_rebuild` per Saved;
- `check_primary_core_projection` per engine and order;
- `_check_primary_query` selector and fill loops;
- `_primary_observed_saved` per revision;
- the stage-1 enumerator loops (RISK:1925-1955, 1985-2001);
- both census dispatch loops (STORE:1124, 1212);
- the key-set and working-eligibility loops;
- the read-back comparison.

**After READ_UNAVAILABLE**, `_trust` is None (STORE:2594), so a retry would pay a full replay. The stage therefore stops further keys (§3.4). The next restart's constructor replay restores trust (decision 5).

**Monolithic costs under M-COST** (x86 and router, production size, below report_wait 8000 ms with margin):
- `graph.ledger` + `dump_json` per `capture_source`, now once per FULL;
- `restore_snapshot`;
- `encode_paper_root`;
- `AuditLog._verify_after`;
- `encode_transition` per observed or QUERY row unless M-SHA holds;
- the O(total fills) fill selector;
- the COMPLETE enumerator, O(history) per call.

## 8. Decision 5: constructor
Unchanged:
- no deadline goes into constructor replay;
- no store/runtime.py hunk;
- the checkpoints are no-ops without a budget (conn:639-649);
- the None default keeps every existing caller byte-identical.

M-CTOR adds a growth control: k restarts × N working keys at the M-BOUND cap.

## 9. Decision 6, Q4, Q5, Q8: the Source-owned lifecycle
**State.**
- `_RuntimeBinding` (PFS:299-323) gains `primary: _PrimaryLifecycle | None` and `s9_started: _S9Start | None`. Both are in `_ECONOMIC_HOLDERS` (PFS:5696), together with 1b8d70c3c's holder-surface pin.
- Lifecycle states: OPENING, OPEN, READY, HELD, FAULTED.
- Distinct registered facts: `terminal` (READY/HELD), `s9_started` and `witness_retired`. None of them is a caller boolean.

**open.** It refuses unless all hold:
- binding runtime, loop and caller match;
- `binding.task is None`;
- `s9_started is None`;
- no `initial_cuts`, `operating_*` or `economic.*`;
- `_protection_operation("has_pending")(self)` is False;
- the receiver issuer is authentic;
- the clock-bundle identities match;
- primary is None, OR a Q4a re-open: HELD with `protection_only` True, no tasks, no loans, no failures and no retirement debt.

A re-open discards the old terminal. It reuses no cut, census or READY: fresh admission, census and horizon from the caller.

OPENING and the owned census task are registered in the same synchronous block. Success moves to OPEN; any error or cancellation moves to FAULTED, synchronously.

**verify(key).** Requires OPEN, the same caller, now < H, a census key not yet done, no live task, no loan, and no revoked or failed key. The owned key task's last synchronous step on error is FAULTED.

**finish.**
- Any failure, live task or loan gives FAULTED and `NativePaperPrimaryStageError`, except the typed census deadline (§6).
- READY iff every key is VERIFIED, the fresh census has zero PRIMARY debt, and no VERIFIED working key has reservation phase UNKNOWN.
- Otherwise HELD. `protection_only` is True iff every key is VERIFIED and every remaining effect is PROTECT_FILL.

**S9 entries.**
- `restore_startup_state`, `restore_operating_state` and `restore_initial_state` refuse during OPENING, OPEN, HELD or FAULTED, or while tasks, loans or failures remain. Each keeps its own code: PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED (PFS:3894, 4061) and PAPER_INITIAL_STATE_ORIGINAL_RUNTIME_REQUIRED (PFS:3507-3509).
- UNOPENED passes, with every original check (Q8: no stronger gate and no fixture migration).
- The first admitted entry sets `s9_started` and consumes the READY witness (§3.15).

**Other operations.** bind_entry (PFS:844) refuses during the stage. quiesce joins stage tasks before the `economic is None` return. close revokes OPENING and OPEN, and releases bindings for HELD, READY and FAULTED-without-work.

**Accessors for Root:**
- `primary_stage_active(self) -> bool`: OPENING/OPEN, a live key task or a live loan. Used by Root's begin_stage exclusion (R-PPS-2).
- `primary_stage_protection_only(self) -> PaperPrimaryStageHeld | None`: the registered HELD terminal iff `protection_only`, there are no tasks, loans, failures or retirement, and `s9_started` is None. Used by Root's Q4a pre-S9 step (R-Q4).

**M5-7 re-derived.** Protection can now be bound before S9, but only through R-Q4 from a protection-only HELD. Reciprocal exclusion is:
- Claude's open refuses while `has_pending`;
- Root's begin_stage refuses while `primary_stage_active`.

**Per-key owned task.** It never sets `binding.task`.
1. Synchronous registration and key READING; then admission(PAPER).
2. Horizon check.
3. Plan: `_NATIVE_FLAT_HISTORY(paper, deadline_ns=bound)` and `_read_native_primary_stage`; classify K.
4. Issue the loan (synchronous). `reads = _protection_operation("receiver_reads")(self, loan)`. `evidence = await _QUERY_ORDER(reads, record, origin.clock, deadline_ns=bound)`. Retire the loan.
5. The Source-side PROTECT_FILL interim.
6. `venue._lock` into resources; synchronous recheck.
7. The twin (`_check_native_primary_stage`) outside any budget; served Saved `is` chain.latest; boot recheck.
8. Issue the capture.
9. `commit_primary_query_async`.
10. Read-back.
11. If allowed (§3.12), steps 4-10 once more.
12. Finally: retire the loan, `_economic_barrier`, `resources.aclose()`, `release_query_disposition`, pop the task, and release closed bindings.

## 10. Startup sequence (SVC `_start`, SVC:524-598)
1. `runtime.start` and calibrate are unchanged.
2. `receiver = NativePaperPrimaryReceiver(runtime)`; `H = now + report_wait`; open, verify each key, finish.
3. **READY:** `restore_startup_risk` (S9 consumes the witness), activation, market, `bind_native_protection`.
4. **HELD with protection_only, when R-Q4 is present:**
   - await Root's pre-S9 protection step. Its SYSTEM receipts install the source through the one installer.
   - That step needs Root's physical retirement.
   - Then one fresh re-open (§9). If still HELD, raise the HELD error.
5. **Any other HELD:** raise `NativePaperServicePrimaryDebtHeldError(held)`, the SAME object on every `start()`. There is no exposure and no S9.
6. **Pristine:** zero keys, zero reads, zero writes.

## 11. Root dependencies (named), interim, OPEN
**Root dependencies:**
- **R-PPS-1:** the RECEIVER role hunk and `receiver_reads` (Q5).
- **R-PPS-2:** the begin_stage exclusion via `primary_stage_active`.
- **R-PPS-3:** the terminal accessor `checkpoint_delivery` behind the PFS shim.
- **R-SPP-1:** the call site after SPP:538 capturing the `outbox_pending` id. The PR174 6a6da2877 helpers are integrated by ordinary merge when released.
- **R-SPP-2:** the Q1b parser and clock DATA for query-origin PROTECT_FILL, plus the cross-boot non-renewing safety path. This gates S6b.
- **R-PROD-1:** `receive_market` that joins its own work before returning, and the Desk adapter. Root's own blockers Q7-DESK-TERMINAL-01 and Q7-DESK-PROGRESS-02 are open.
- **R-Q4:** the pre-S9 protection actor binding and step.
- **R-NF:** the Q3 consumer.
- **R-APP-1:** app.py wiring against frozen S8.
- **R-APP-2:** scheduling `refresh_market_once`.

**Interim, adding no authority:**
- no stage venue read (QUERY_READ_PATH_PENDING);
- no PROTECTION completion and no consumption row;
- no lending; typed cursor debt plus the SUBMIT fence;
- a QUERY that would carry PROTECT_FILL is HELD;
- not-found is HELD;
- working orders stay unresolved until R-NF and Q-E.

**OPEN:** Q-A to Q-F; all runtime, native and phase acceptance; and the measurements in §13.

## 12. Mutants (each control shows one RED)
**Read path and QUERY journal:**
- stage sets binding.task;
- the stage uses the default latest arm;
- STREAM evidence in the QUERY prepare;
- first-match selector;
- QUERY STEP unchecked, or from another lifecycle;
- boot field from TX2;
- frozen evidence clock.

**Completion rules:**
- VERIFY closed without a later clean Q;
- FREEZE closed by an UNKNOWN Q;
- ADOPT closed by a single read;
- TWO_STABLE closed by unequal snapshots;
- KEEP closed without H1_UNKNOWN;
- a query-origin debt routed to v1;
- PROTECT_FILL closed by a checkpoint from another FULL.

**Receipts, cursor and lending:**
- twin skipped without its own receipt;
- AlgoEvent skipped without PROTECTION_CONSUMED;
- SUBMIT sent with cursor debt;
- second lending in one host;
- RETURNED before the FIFO barrier;
- predicate raises for a returned genuine capture;
- forged lookalike read before the identity check.

**Source accounting:**
- `_source` setter outside the installer;
- receipt source not verified.

**FULL markers and the S0b index:**
- ENTERED before BEGIN;
- ROLLED_BACK on a COMMIT error;
- weak-keyed disposition cell;
- index served outside `_consume`;
- index mutation before the last checkpoint;
- UNTRUSTED ignored.

**Lifecycle and S9:**
- READY with PROTECT_FILL or UNKNOWN-phase working;
- S9 in OPENING or HELD;
- open after S9;
- re-open from a non-protection-only HELD;
- HELD counted as retained;
- READY witness reused by a second S9;
- outer budget around the census;
- a checkpoint removed (measured to bite).

## 13. Measurements still required
**Linux unless host DATA suffices:**
- **M-P4:** second-SUBMIT join.
- **M-GTX:** GTX/IOC intake and effects.
- **M-MKT:** market op physical type; head equals host; MARKET Saved projection.
- **M-CLOCK:** venue fallback clock and origin-clock identity at the stage point.
- **M-PROJ, M-SHA, M-BOOT, M-BOUND.**
- **M-BUSY:** genuine BEGIN failure from a second connection holding RESERVED.
- **M-SUBMITDEBT.**
- **M-SRC:** the Store `capture_source` after TX2, O2, observed and SYSTEM versus the receipt fields, which fixes the installer's extra equalities.
- **M-COST:** a baseline at S1, and the QUERY-inclusive gate after S6a.
- **M-INC, M-CTOR (with growth), M-ROOT.**

**Dropped:** M-FK. It has no genuine producer (M6-11), so the COMMIT-error row is a labelled DATA classification test.