# Stage 2 design, revision 4: native PAPER PRIMARY effect receiver

Status: DESIGN ONLY. No source was edited or committed. This is not a runtime, native, gate or phase claim. The worktree `C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_543c4947-ec3-5` was detached at `04e44aca2`, the union was applied uncommitted for reading, then restored with `git checkout -- src` (clean, HEAD 04e44aca2).

## 0. Notation and what was measured in this revision

**Notation.**
- `04e:` is the file at 04e44aca2.
- `U:` is the same file after `git apply` of union 5477. The six results hash to 7e8a804c (NP), 12ca0005 (STORE), 593b4dd5 (RISK), b2639fc3 (PFS), fa5af41d (RT) and b5cbd9d2 (SVC), equal to the packet.
- `P:` is a line of the union patch.
- `bee:` is bee85fd0: V = adapters/paper/venue.py, PPS = sys/service/paper_protection_source.py, SPP = store/repos/paper_protection.py, PROD = sys/service/paper_protection.py, conn = store/connection.py.
- `nf:` is 471a58ea paper_recovery.py.
- `S1h:` is stage-1 head d838e68d2.
- Copies are in `C:\Users\NSDAA\AppData\Local\Temp\claude\5c16bbc29a688ce1\85437152-55c0-479b-ac80-6607b16cd72c\scratchpad\s2r4\`.

**New measurements (read-only), each cited where used:**
- **M4-1.** The STREAM-only lifecycle refuses every QUERY: 04e:NP:1288-1290 (`PAPER_PRIMARY_ORIGINAL_STREAM_EVENT_REQUIRED`). It needs per-trade event facts (04e:NP:1299-1308), and it reads `origin["fill_ids_json"]` and `origin["disposition"]` (04e:NP:1291, 1340). `_primary_observed_terminal` (U:NP:1342-1392) reads only `origin["disposition"]`, and the evidence only through note_payload and apply_evidence.
- **M4-2.** JOURNAL work custody needs `captured.actor()` and `captured.engine()` non-None, the same repository, root and task (04e:NP:2929-2945). The custody is just strong retention of `(actor, engine, lease)` through reap (2945, 2988); no other use (U:NP grep `_journal_owners`).
- **M4-3.** Delivery dedup and fill ids are per-reception RAM (U:PFS:2190-2198). The venue ACKs once per completed batch (bee:V:1652-1655). The window restarts at the durable cursor (U:STORE:3672-3680).
- **M4-4.** The prefix rule forbids skipping a non-Account event inside one Saved: `UNACCOUNTED_INITIAL_EVENT_SKIPPED` 04e:RISK:1363 and `UNACCOUNTED_EVENT_SKIPPED` 04e:RISK:1390.
- **M4-5.** The Writer transaction (bee:conn:770-819) runs COMMIT at 795. A single `except BaseException` covers body, COMMIT and post-COMMIT errors. ROLLBACK runs only `if _in_transaction(conn)` (810-811), and a failing ROLLBACK re-raises its own error. `writer.transaction_active` is `conn.in_transaction` (bee:conn:503-504).
- **M4-6.** `read_budget` is legal inside a FULL and denies writes and transaction statements (bee:conn:665-723). `transaction()` refuses while a budget is active (bee:conn:776-779). Root's own precedent (bee:SPP:518-543) is: a pre-FULL budget block, an in-FULL `with writer.read_budget(budget)` recheck, writes outside it, then a post-commit `_sync` under budget.
- **M4-7.** `publish_pending` runs all its checks before its first write (U:RISK publish_pending: the CAS, `_economic`, `_check_*`, `_next_machine`, `_check_audited_records` and the head check, then `AuditLog.append_pending` and `outbox_pending`).
- **M4-8.** `tools.query_order(reads, record, clock, *, deadline_ns)` (tools.py:911-943) returns None for every non-ACCEPTED result. The raw VenueResult is therefore needed to tell `paper:deadline` NOT_SENT apart from -2013 not-found (bee:V:1293-1303).
- **M4-9.** Source.latest and Source.install route through `query_current` first (P:1011-1022, U:PFS:3297-3354). The default arm needs `binding.task` to be the current task (U:PFS:4662-4672). It is None after bootstrap (U:PFS:2919) and is set only by bootstrap and S9 owned tasks (U:PFS:2835, 3514, 4012, 4298).
- **M4-10.** Venues exist before S9. Bootstrap restores them into `binding.venues` and `venue_inputs` (U:PFS:2934-2995). `bind_protection` and `_economic_venue_binding` need `binding.economic`, which only exists after bind_entry (bee:PPS:172-193). Revision 3's venue authentication through `_economic_venue_binding` was therefore impossible before S9; this is corrected in §7.4.
- **M4-11.** The venue clock is `market_operation_clock(source, venue)` (a Claude PFS method, U:PFS:1004-1013) before `market.capture_clock()` (bee:V:221-229). A market op builds its clock from a captured funding cut (U:PFS:1121-1129), and bootstrap captures cuts before S9 (U:PFS:2854, 2934).
- **M4-12.** `_account_journal_physical` (U:NP:3800+) installs root, digest and machine, but not `_source`, for both JOURNAL and SYSTEM receipts. Only the constructor and `_account_economic_physical` assign `_source`. S9 compares it at U:STORE:1081 and 1235. NativePaperSourceV2 = the economic part plus `risk_publication_id`, `risk_revision`, `risk_audit_head` and `risk_ledger_json` (risk_inputs.py:2204-2219; capture_source U:RISK:1625-1653).
- **M4-13.** The served Saved carries the complete native projection. `transition.orders[*].normal = project_order(core.profile, row)` and `transition.fills[*].fill = project_fill(...)`, both validated against `native_facts(state)` (paper_ports.py:483-531, PaperTransition.scope_matches). STREAM trade_id equals VenueFill.trade_id, `PAPERF-{key}-{index}` (04e venue.py:395, paper_ports.py:469). The venue selector is the last own row by client id (bee:V:1309-1314).
- **M4-14.** E2 QUERY semantics:
  - ACKED + QUERY NEW at an equal exchange ms is not older (`_PRIORITY` STREAM 0 < QUERY 2, exec_machine.py:108, 518-525), so `_remember` clears due and effects are `()`.
  - `_conflicting_step` can return VERIFY_ORDER (599-639).
  - `_uncertain` gives FREEZE_ENTRY, KEEP_RESERVATION and VERIFY_ORDER (323-340).
  - `_next_order` replays `apply_evidence` for any source (U:RISK:690-702).
- **M4-15.** The stage-1 enumerator re-reads every completion row against the head (S1h:RISK:1923, 1937-1972, head bound 1217). Union protection consumers call it at earlier replay positions (U:STORE:2694-2706, bee:SPP:150-157, 262-268).
- **M4-16.** Stage-1 tests assert the debt-only derivation refuses VERIFY_ORDER (test_paper_primary_effect_completion.py:380-439, 833-851; test_native_paper_primary_effect_receiver.py:133-161). A v2 derivation that needs an explicit verified QUERY input leaves them valid unchanged.
- **M4-17.** `trader.sys.service` already imports `trader.execution.tools` (exec_wiring.py:30). PFS imports `trader.execution.dispatch` (U:PFS:49-58).
- **M4-18.** `refresh_market` has no production caller; only test_native_paper_market_refresh.py calls it (12 sites).
- **M4-19.** The S9 entries' fence (U:PFS:3864-3890, 3500-3505, 4031-4050) refuses on `binding.task`, `operating_*`, `has_pending` (P:1030-1036) and `economic.operations/market_pending/issued`.

## 1. What changed from revision 3

1. **QUERY H1 lifecycle.** A QUERY-specific H1 lifecycle replaces the false claim that the QUERY path reuses the lifecycle "unchanged" (§2.3).
2. **Durable delivery consumption.** A durable, replay-checked rule plus an explicit skip amendment replaces the RAM-only dedup and the false crash-window claim (§3.2).
3. **Custody.** Pre-S9 JOURNAL custody is named: actor = receiver, engine = stage lifecycle, lease = per-key lease (§2.6).
4. **BODY_DONE marker.** The classification uses a BODY_DONE marker and body-exception identity, never "except after rollback" (§4).
5. **In-FULL budget.** Read-only segments run under `writer.read_budget` inside the FULL, before any append, as at bee:SPP:528-529 (§5).
6. **Original query_order.** The original `tools.query_order` is called through a closed one-method adapter (§2.2).
7. **RAM source accounting.** One deterministic installer inside `_account_journal_physical` covers every JOURNAL and SYSTEM receipt. The (d)/(e) dual installer is removed (§2.8).
8. **READY needs zero debt.** READY requires zero remaining PRIMARY debt. PROTECT_FILL-only debt is HELD `PROTECTION_PENDING` (§7).
9. **Weak S9 gate.** The S9 gate is exactly Root's stated form; UNOPENED passes (§7.2).
10. **Format gate.** The QUERY format is gated on Root. Until then, a QUERY with PROTECT_FILL is refused before the FULL (§2.10).
11. **MARKET reception.** It re-derives its host after admission and lock, and is registered in the existing `economic.operations/issued` maps (§3.3).
12. **Replay-position index.** A position-indexed completion and debt index moves into S0b (§2.5).
13. **Venue clock and authentication.** The clock comes from the Claude-owned `market_operation_clock` arm. The venue is authenticated by `binding.venues/venue_inputs` (M4-10, M4-11).
14. **Decision 1 restart criterion.** It stays OPEN for resting orders, blocked on the S9 owner (§2.9, Q3).

## 2. Decision 1: durable E2 QUERY journal

### 2.1 Key set
The stage reads exactly the keys K where:
- the dispatch is PRIMARY/PAPER/ORDER and SENT; and
- either the order head is non-terminal, or some pending debt of K contains VERIFY_ORDER.

This is E2's restart verification of every SENT working order. It also closes the SUBMIT-FULL crash window: a SENT order with no observation row.

Two other cases:
- A VERIFY debt on a non-SENT key is `NativePaperPrimaryCorruptionError`.
- NOT_SENT and CREATED keys are never read; `_complete_actual_not_sent` is the genuine zero-read negative.

### 2.2 Evidence through the original E2 path
**The fenced original.** PFS captures `trader.execution.tools.query_order` at module initialisation, fencing its code and globals (lessons 38/59). The import edge is measured in M4-17. It calls:

`await _QUERY_ORDER(_ReceiverReads(loan), record, origin.clock, deadline_ns=key_bound)`

**The adapter.** `_ReceiverReads` is a closed slots class with exactly one method, `order_by_client_id(key, client_id, *, deadline_ns)`. That method:
- forwards to the fenced `dict(_NATIVE_FLAT_VENUE_DECLARATION[1])["order_by_client_id"](loan.venue, key, client_id, deadline_ns=min(deadline_ns, loan.deadline_ns))`;
- holds `loan.reads == 1` around the call;
- stores the raw returned VenueResult as DATA in `loan.result`.

**Evidence and classification.**
- The evidence is exactly the original output, including its re-built `VenueResult(result.outcome, result.snapshot)` (tools.py:942). There is no object-identity deviation.
- If query_order returns None, the stage classifies by value from `loan.result`:
  - outcome NOT_SENT with rule `paper:deadline` gives READ_UNAVAILABLE;
  - anything else gives QUERY_NO_NATIVE_FACTS.
  Both mean zero writes and a HELD key.
- ToolError `E14_QUERY_RECORD_REFUSED` or `E14_CLOCK_REFUSED` gives Corruption.

### 2.3 QUERY H1 lifecycle (new, NP)
`_primary_query_lifecycle(ledger, record, previous, evidence, served, origin) -> (changed, effects, transition)`

1. `changed, effects = apply_evidence(previous, evidence)`.
2. `item = _primary_reservation(ledger, record, previous)` (unchanged original). Require `item.known_filled_units == previous.cumulative_quantity`, as at 04e:NP:1286-1287.
3. Require `evidence.source is QUERY`, `evidence.event is None`, a VenueResult result, and a VenueOrder snapshot.
4. Let `delta = changed.cumulative - previous.cumulative`.
   - **If `delta > 0`**, select the own fills of the served Saved: `served.transition.fills[*].fill` with `client_id == record.client_id`, `order_id == snapshot.order_id`, ownership OWN and key == record.instrument, in transition order (trade index).
     - Their prefix sum must reach `previous.cumulative` exactly at a fill boundary; otherwise refuse with `PAPER_PRIMARY_QUERY_FILL_PREFIX_REQUIRED`.
     - The remaining fills are the new fills. Their sum must equal delta, and every side must match the reservation direction.
     - `origin.fills_json` must equal their canonical list `[{trade_id, order_id, quantity, price, event_time_ms, utc_ns}]` copied from PaperFillFacts.
     - Then add ONE H1 `Fill(ReservationEvent(FILL, cause, binding, delta, content_hash(note)))`, where `cause` is the same note-hash cause formula as 04e:NP:1294. The duplicate, faults and changed refusals are as at 04e:NP:1313-1314.
   - **If `delta == 0`**, `fills_json` must be `[]`.
5. `transition = _primary_observed_terminal(ledger, record, previous, evidence, _QUERY_APPLIED, transition)`. This is the original function, unchanged. `_QUERY_APPLIED` is the module constant `{"disposition": "APPLIED"}`, the only key the function reads (M4-1). The TERMINAL and UNKNOWN facts and cause therefore come from the actual QUERY transition.

**Why the fill branch is QUERY-specific.** The STREAM fill branch needs per-trade event facts that a VenueOrder snapshot lacks (04e:NP:1299-1308; paper_ports.py:411-434). This is the measured cause, and the served Saved's PaperFillFacts are the original per-trade source.

`prepare_native_paper_query(base, machine, record, evidence, origin_json, served, *, parent) -> PaperQueryCalculation` mirrors `prepare_native_paper_observed` (04e:NP:1375-1429) with QUERY in place of STREAM. It requires dispatch SENT and exact effects_json. QUERY rows are never DUPLICATE.

### 2.4 Closed origin `trader.native-paper-primary-query.v1` and replay
**The closed field set** (canonical JSON, exact set):
- format;
- head_publication_id == value.parent_publication_id;
- served_event_id, served_audit_sequence, served_sequence, served_revision, served_transition_sha256;
- dispatch_json == value.dispatch_json;
- evidence_json == value.order_evidence_json;
- effects_json;
- fills_json;
- projection == `trader_domain.paper_ports.project_order.v1`.

**The outer binding** copies `_native_primary_observed_origin` (U:RISK:465-494), with `type(evidence.event) is OrderEvent` replaced by: source QUERY, event None, and result a VenueResult.

**Replay, `RISK._check_primary_query(writer, value, cut, query_served)`.** It runs next to `_check_primary_observed_economic` in `verify` and `publish_pending`. It checks:
- (a) `query_served` is the scope chain's latest revision at this replay position, compared by field identity (event_id, sequence, audit_sequence, revision, transition sha256). STORE passes `chain.latest` from `_consume`: O(1), no revision scan.
- (b) `check_primary_core_projection(served)`.
- (c) Whole-result canonical equality: the stored VenueResult equals `VenueResult(ClassifiedOutcome(ACCEPTED, "paper:committed_read"), sel)`, where `sel` is the LAST `served.transition.orders[i].normal` with `key == record.instrument` and `client_id == record.client_id`. All fields are compared, not nine. The selector equivalence to the venue's `_find_order` is measured (M-PROJ) with a first-match mutant.
- (d) effects_json equals `apply_evidence(previous at this position, evidence)` effects.
- (e) fills_json equals the §2.3 derivation over `served.transition.fills`, and is disjoint from the consumed-fill index (§3.2).

Unknown projection tags are refused. A future tag keeps the v1 derivation for old rows.

**Closed tables this format must join** (each with an absent-row or donor control):
- PaperRiskEvent origin validator (U:RISK:265-290): new QUERY arm;
- `_next_machine`/`_next_order`: unchanged, because they already replay QUERY (M4-14);
- the RT `_publish` isinstance list (U:RT:776-786): add `PaperQueryCalculation`;
- the NP issuer economic table (U:NP:4596-4630): add `_publish_native_primary_query`;
- the STORE journal dispatch arm (U:STORE:1755-1766): add the `_NativePaperQueryInput` arm;
- `_NATIVE_PAPER_JOURNAL_ORIGINALS` (U:NP:5356-5368, also consumed by paper_order_records.py:981): add `commit_primary_query_async`;
- `_check_native_paper_journal` and `_finish_native_paper_journal` (U:NP:5270, 5326): add type arms.

There are no rows in the "ports declaration"; it is generated from vars (U:STORE:592-606).

### 2.5 Discharge: completion grammar v2 and replay-position index
**Grammar v2.** `trader.native-paper-primary-effect-completion.v2` has per-rule closed discharge rows:
- the H1 rules exactly as v1: `{rule ∈ {H1_TERMINAL_IN_PUBLICATION, H1_UNKNOWN_IN_PUBLICATION}, reservation_id, reservation_event_id, units}`;
- `{rule: "E2_QUERY_JOURNAL", query_publication_id}`, allowed only for VERIFY_ORDER.

The kinds a v2 row may name are `_RESERVATION_EFFECTS | {VERIFY_ORDER}`. v1 rows and the v1 codec are unchanged and still verify.

**Debt-only derivation unchanged.** The stage-1 debt-only derivation (`derive_primary_effect_completion`, S1h:RISK:1148-1178) is unchanged and still refuses VERIFY with EXECUTOR_UNAVAILABLE. The stage-1 oracle tests in M4-16 stay valid and unchanged.

**New pure function.** `derive_primary_effect_completion_v2(event_id, audit_sequence, value, *, query: _VerifiedQuery | None)` takes the explicit verified QUERY DATA `(publication_id, sequence, dispatch_key)`. VERIFY_ORDER is discharged iff:
- `query` is not None;
- `query.dispatch_key == debt.dispatch_key`;
- `query.sequence > debt publication sequence`.

The other effects follow the H1 rules.

**Hold rules.** A debt containing KEEP_RESERVATION is never completed by the stage (HELD `KEEP_RESERVATION_UNRESOLVED`). PROTECT_FILL, INCIDENT, ADOPT and the other unavailable kinds still refuse.

**Write rule (in the Q FULL).** After `publish_pending` returns Q's pending event id, `_complete_primary_effects_with_query(writer, current, debts, query=_VerifiedQuery(Q pending id, Q pending sequence, K))` appends one v2 row for each pending debt of K whose effects are all discharged.

**Replay rule (S0b index).**
- STORE `_consume` gains a branch for `PAPER_PRIMARY_EFFECT_COMPLETION_KIND` rows. At that position, Q (same FULL, lower outbox sequence) has already been verified by `_check_primary_query` and recorded in `_verified_queries`.
- The row is checked once by the shared pure check against its debt and that verified Q, then indexed in `_verified_completions`.
- `_pending_debts` is maintained incrementally: add on a verified observed or QUERY row with effects; remove on a verified completion.
- `reset_replay` clears all three.
- `primary_effects_pending(writer, current)` returns the index snapshot when `current is self._publication`. This removes the O(n) per call re-read and the BEYOND_VERIFIED_HEAD failure at earlier positions (M4-15).

**Equivalence.** The write-time derivation uses the in-FULL Q calculation, which publish_pending verified with the same `_check_primary_query`. Replay uses the verified Q at its position. A control writes, replays and requires byte-identical rows. Mutants: Q of another key, Q before the debt, Q unverified.

Stage-1's public completion API becomes private. The census control is scoped to the completion methods only, because `verify` and `publish_pending` already take PaperSaved at 04e:RISK:1076-1137.

### 2.6 Custody: `_NativePaperQueryInput` through the existing journal arm
`_NativePaperQueryInput` is frozen, slots and weakref, registered in `_QUERY_INPUTS` with a witness. Its fields are:
- repository;
- actor: weakref to the NativePaperPrimaryReceiver;
- engine: weakref to the issued `_PrimaryLifecycle`;
- task;
- lease: the per-key `_PrimaryStageLease`;
- root, machine, record, evidence, deadline_ns;
- served: the field-identity tuple;
- source_before: the NativePaperSourceV2;
- origin_json.

It is passed as `journal=` to the unchanged NativePaperWork constructor (04e:NP:2929-2945). `_check_native_paper_journal` dispatches the new type to `_check_native_paper_query`, which calls the Source's `check_primary_query_capture` (mirroring the observed arm, U:NP:5270-5280). The strong owners retained through reap are therefore (receiver, lifecycle, lease). The refusal code is the existing `PAPER_JOURNAL_SAME_ORIGINAL_WORK_REQUIRED`.

Controls:
- a donated receiver, lifecycle or lease is refused;
- absent owners are refused;
- an unregistered or copied capture is refused.

Work kind stays JOURNAL, so the RT JOURNAL deadline branch (U:RT:587-591) uses `captured.deadline_ns`.

### 2.7 Owner method and Store FULL
**`NP.commit_primary_query_async(capture)`** copies `commit_primary_observed_async` (04e:NP:4011-4074), including:
- the pre-queue horizon refusal, before work exists, without `_closed`, code `PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE`;
- success-path `backend._retire`, `_finish_native_paper_journal` and `del self._works[work]`;
- `_closed=True` on an in-try error.

**`STORE._publish_native_primary_query(work, captured)`** follows U:STORE:1887-1982 and bee:SPP:518-543:
1. **Pre-FULL** `with writer.read_budget(check)`: `_sync`; fingerprint; machine; capture_source equal to `captured.source_before`; served equal to `chain.latest` by field identity; `prepare_native_paper_query`; derive the completions.
2. Mark **ENTERED**, then `with writer.transaction():`
   - `with writer.read_budget(check)`: fingerprint and capture recheck, `_check_primary_query`, and the completion re-derivation against the index;
   - `append_records_pending`;
   - `publish_pending(..., query_served=served, read_check=check)` — publish_pending runs its own read-only check section under that budget and closes it before its appends (M4-7);
   - the completion appends;
   - `preview_machine` checkpoint;
   - mark **BODY_DONE** as the last statement of the with-body.
   An inner try records the body exception object.
3. Then mark **COMMITTED**, issue the receipt, set `work._physical_commit`, then `_account_native_paper_journal` (§2.8).
4. **Post-commit:** `_trust=None`, then `with writer.read_budget(check): _sync`. A refusal here is a committed result (§4).

**ROLLED_BACK** is marked in an outer except only when all of these hold:
- the propagated error `is` the recorded body exception;
- `writer.transaction_active` is False;
- the phases are exactly (ENTERED,).

### 2.8 RAM source accounting: one installer
**The installer.** `_account_journal_physical` (U:NP:3800+), the single existing installer for JOURNAL and SYSTEM receipts, additionally installs a derived `_source` under `self._publication`. Preconditions:
- `self._source.risk_publication_id == installed_machine.publication_id` (the source was current);
- economic part unchanged.

The derived value is:

`NativePaperSourceV2(version=2, economic_source=self._source.economic_source, economic_event_id=..., economic_audit_sequence=... (unchanged), risk_publication_id=receipt.machine.publication_id, risk_revision=after_book.revision, risk_audit_head=after.head, risk_ledger_json=canonical(after_book.ledger))`

Postcondition: `source.risk_publication_id == machine.publication_id`.

**Properties.** There is no replay, read or second installer. The (d)/(e) design is removed. `_retire_journal_physical` calls the same accounting only when not yet accounted, and is infallible apart from integrity errors. ECONOMIC receipts keep their verified receipt source (04e:NP:3761).

**Controls.**
- After TX2, O2, observed, QUERY and a protection SYSTEM FULL, the derived source equals `capture_source` (Linux).
- Mutant: skip the install, and the in-process S9 join goes RED at U:STORE:1081/1235.
- Census: no other site assigns `_source`.

### 2.9 Outcomes
- **ACKED + QUERY NEW.** Effects are `()` (M4-14). The ACK debt's VERIFY is discharged by E2_QUERY_JOURNAL and a v2 row closes it in the same FULL. The key is VERIFIED.
- **Resting order.** The order stays ACKED (non-terminal). The current S9 still refuses it: U:STORE:1124-1139 marks it unresolved, nf:199-200 refuses unresolved, nf:246 `COMPLETED_PRIMARY_REQUIRED`. **Decision 1's restart criterion is therefore OPEN, blocked on the S9 owner (Q3).** The S7 control records that S9 refusal as an expected RED tied to Q3, never as an acceptance pass.
- **ACKED or SENT + QUERY FILLED.** H1 FILL comes from the served fills. The effects include PROTECT_FILL, so a new Q debt is created (subject to §2.10).
- **Terminal head + agreeing QUERY.** VERIFY is discharged. A conflicting QUERY gives INCIDENT, a Q debt and HELD `EXECUTOR_UNAVAILABLE`.
- **A Q transition that re-requests VERIFY_ORDER** (`_conflicting_step` or `_uncertain`) gives HELD `QUERY_VERIFY_UNRESOLVED`: a content hold, not retryable, never READY.

### 2.10 Format gate for QUERY-learned PROTECT_FILL
Root's census reads the shared enumerator. `_capture_protection_origin` parses only v1 observed rows and needs a v1 first fill (bee:SPP:276-330). So:
- S6's freeze and merge, not only its positive control, are gated on Root's ACK of §2.4 and the delivered parser hunk (Q1b).
- Until then, `prepare_native_paper_query` refuses before the FULL any Q whose own effects contain PROTECT_FILL. The key is HELD `QUERY_PROTECTION_FORMAT_PENDING`: zero writes, and nothing enters the shared enumerator.

## 3. Decision 2: MARKET-hosted reception

### 3.1 Host amendment (RISK; v1 bytes unchanged)
As revision 3: the closed host table `{SUBMIT_ORDER, MARKET}` replaces the literal at 04e:RISK:1308 (U:RISK:1341). The SUBMIT branch is byte-identical. The MARKET-only clause adds:
- reply_kind NONE and reply_json `null`;
- the `MARKET:` operation_id prefix;
- `observed_saved.sequence <= economic_saved.sequence`.

All other rules are unchanged: cut, parent ECONOMIC, complete sequence, lineage, prefix to the host row, and fill identity. Causal control: the same MARKET-hosted row is RED before and GREEN after.

### 3.2 Durable delivery consumption (replay-checked, any host)
**The index.** RISK replay maintains a position-indexed index (S2; cleared by reset_replay):
- `_consumed_deliveries[(scope, transition_event_id, event_ordinal)] = observation_id`;
- `_consumed_fills[trade_id] = row_id`, from observed fill_ids_json and QUERY fills_json;
- `_query_cover[dispatch_key] = served_sequence`, from verified QUERY rows.

**New refusals for any PRIMARY_OBSERVED row R, whatever its host:**
- `PAPER_PRIMARY_DELIVERY_ALREADY_CONSUMED` if (scope, transition_event_id, ordinal) is consumed;
- `PAPER_PRIMARY_FILL_ALREADY_CONSUMED` if any of its fill ids is consumed;
- `PAPER_PRIMARY_DELIVERY_COVERED_BY_QUERY` if `_query_cover[K] >= observed_saved.sequence`.

**Skip amendment** (explicit contract change to 04e:RISK:1363 and 1390). A skipped earlier delivery in the same Saved is accepted iff it is an AccountEvent (unchanged), or an OrderEvent that is consumed or QUERY-covered at this replay position. AlgoEvents and every other event are never skippable (unchanged).

**Reception mirrors it.** `_native_event_window` snapshots, on the same Writer read, `consumed` (pairs for the window's Saved ids) and `cover` (key to served_sequence) into two new fields of the closed `_NativePaperEventWindow`. For each delivery the reception then either journals (unchanged path) or accounts it with no write when it is consumed or covered. `primary_batch_completed` and the ACK are unchanged. The SUBMIT host's `order_steps == 0` MISSING rule (U:PFS:2329-2333) is unchanged, because a SUBMIT's own Saved holds the new order's events.

**Controls** (all with zero new rows and the runtime intact):
- a SUBMIT-hosted row followed by a MARKET-hosted duplicate: RED before, GREEN after;
- a partial batch stopped by an AlgoEvent, then the next refresh;
- crash after a MARKET FULL, restart, QUERY FILLED, then the next reception.

Mutant: per-reception RAM fill ids only.

### 3.3 Reception owner, registry and host recheck (PFS)
**The owner.** `_MarketReception` is frozen, slots and weakref, registered in `_MARKET_RECEPTIONS` with a witness. Its fields are source, binding, caller, actor, engine, market_physical (the market op's `_NativeEconomicCommit`, captured before market retirement), market_saved, deadline_ns and phase (`_EconomicPhase`, physical None).

**Registry.** In refresh_market, after `await shield(task)` of the market op returns its outcome, a synchronous fence runs (the U:PFS:1024-1029 predicates again). The reception task is then created, and the task and reception are registered in the existing `economic.operations[task]` and `economic.issued[id(reception)]` maps before the first await. quiesce (U:PFS:4444-4464), close (U:PFS:4466-4495), the refresh, SUBMIT and S9 fences (M4-19) and `has_pending` all see it with no new predicate. It is removed in its own finally, after resources aclose.

**Type arms.** Closed arms are added in `_economic_issued`, `primary_delivery_owner`, `check_primary_delivery`, `_primary_completion`/`_check_primary_completion`, `primary_observation_capture`/`check_primary_observed_capture` and `_retire_primary_completion`. `_market_task_operation` and `_economic_task_operation` stay closed to their own types (U:PFS:5045-5059, 5384-5396). The reception's venue clock is therefore the live `capture_clock()`, exactly like SUBMIT reception.

**Host recheck.** The task enters `repository.admission(PAPER)` and `venue._lock`, then re-derives the host synchronously on the Writer:
- the risk head is still the market op's ECONOMIC publication;
- `_financial_saved is market_saved`.

If either moved, or a fence fails, it returns DATA `host=NOT_RECEIVED_HOST_MOVED`: no write, no failures entry, cursor unchanged. The events stay for the next host.

**Outcomes.**
- Zero PRIMARY events: a valid no-op (no MISSING).
- An AlgoEvent, a non-PRIMARY OrderEvent or an unowned event: the generator is closed before that batch's ACK, `PaperMarketCursorDebt` is recorded, nothing goes to failures, and the reception retires normally.
- refresh_market returns `PaperMarketRefresh`; there is no production caller (M4-18), and the 12 test sites migrate in the same PR.
- A reception FULL error retires the runtime through the existing boundary. A Source-side integrity error retires the reception's resources and propagates; it reaches failures only if physical cleanup failed.

### 3.4 Crash windows (corrected)
**Crash after a MARKET or SUBMIT FULL, before reception.** The fills are in the venue chain and the cursor is un-ACKed. At restart the stage QUERYs every SENT non-terminal key. FILLED gives H1 FILL from the served fills and covers those deliveries. The first later reception skips covered and consumed deliveries. There is no double count, no INCIDENT and no retirement. Revision 3's "delta 0" claim is withdrawn.

**Crash mid-batch.** The consumed pairs are skipped on re-delivery.

### 3.5 Producers
- **S1 controls on unchanged source:** M-P4 (second-SUBMIT join, bounded, not the fix) and M-GTX (GTX at the crossing ENTRY_PRICE, or IOC, intake first).
- **Hosts:** the GTX zero-fill terminal is received by MARKET reception (end-to-end positive). The genuine FILLED-origin helper for Root (protection and nonflat positives) is `_actual_primary` + `refresh_market` + MARKET reception, giving a durable PRIMARY_OBSERVED fill and PROTECT_FILL.

## 4. Decision 3: horizon and classification

- **No new work after expiry.** `H = deadline_ns` of open is captured once. Each key's bound is `min(caller, H)`. The horizon, revocation and Source-closed are checked synchronously before admission, after the read, before capture and before commit (no await in between). At `now >= H` the key is HELD `HORIZON_NOT_SENT`, with zero reads and writes and the runtime intact. A pre-queue refusal is matched by exact class plus code plus the raising code object of `commit_primary_query_async` (lesson 62).
- **Classification only after physical retirement.** On any error after work creation, the per-key task calls the new Claude RT port `runtime._retire_primary_failure()` (`_revoke_exposure(); return _begin_retirement()`), because post-`_publish` refusals set only NP `_closed` (04e:NP:4044-4072). It awaits that task shielded, then reads `runtime._primary_physical_reaped()` (`_retired and _job.physical_reaped`). The order is:
  1. A receipt (`work._physical_commit`) or COMMITTED gives `NativePaperPrimaryCommittedThenRefusedError`, even if accounting, retirement or read-back failed. A late known FULL lands here, is never UNKNOWN and is never replayed.
  2. Reaped, with ENTERED absent (no BEGIN executed) or phases exactly (ENTERED, ROLLED_BACK), gives `NativePaperPrimaryNotSentError`. The runtime is retired by the existing boundary.
  3. Anything else gives `NativePaperPrimaryOutcomeUnknownError`: BODY_DONE without COMMITTED (a COMMIT-time error), a ROLLBACK error that replaced the body error, ENTERED alone, or not reaped.
- **Write-once markers.** The markers are write-once registered NP DATA keyed by work, in forward order only, always subordinate to the receipt.
- **Kept unchanged.** The existing post-FULL currentness refusal (U:RT:775, 04e:NP:3379-3383) is kept and typed CommittedThenRefused.
- **Read-back** (fresh census after commit, bound H). A deadline refusal from the Claude check closure (typed `NativePaperPrimaryReadDeadlineError`) gives VERIFIED with `readback=UNCONFIRMED`. Any other read-back failure gives CommittedThenRefused. It is never READ_UNAVAILABLE or NotSent.
- **Cancellation.** The caller does `await asyncio.shield(task)`, sets `pending.revoked` on BaseException and re-raises the SAME object (lesson 37). The owned task completes physical retirement. Classification and the finally steps run with `allow_closed`; revocation never suppresses classification, which is a read of retained DATA.
- **Re-releasing bindings.** After a joined retirement, the owned task's finally calls the Claude PFS `_release_closed_bindings(source)`. This clears `bound` iff `closed[0]` and nothing is retained, using the same retained predicate as close, so RT `_retire`'s earlier close (U:RT:889-891) cannot leave bindings held.
- **Finish under H.** `finish_primary_stage` takes no new deadline:
  - if `now < H`, a fresh census under H;
  - if `now >= H`, no read. HELD(retryable) with `census_fresh=False` carries the debts derived from the open census and the per-key results. HELD grants nothing.

## 5. Decision 4: budget

**The check closure.** `_primary_read_check(paper, writer, deadline_ns)` has the read_check shape (bee:SPP:110-124) and raises the typed `NativePaperPrimaryReadDeadlineError(RepositoryConflictError)`, code `PAPER_PRIMARY_PHYSICAL_READ_DEADLINE_EXPIRED`. Blocks are sequential and never nested.

**The union census.** `_read_native_operating_recovery(writer, history, repository, *, deadline_ns)` and `_check_native_operating_recovery(..., *, protection=(census, deadline_ns))` keep the union signatures and the 4-tuple (P:348-394). Their Claude segments run in their own budget blocks:
- Segment A (`_check_native_restored_history`, machine join, `_native_primary_effects`, dispatch loop) closes before `_read_native_protection_census`, which opens its own budget (U:STORE:2655-2661).
- Segment B (U:STORE:1207-1243) runs after `_recheck_native_protection_census`.

No caller wraps the census. RED control: an outer wrap raises `WRITER_READ_BUDGET_OWNERSHIP_REQUIRED` (bee:conn:673-676).

**Census carried through plan, twin and read-back.** The expected read-back census is:
- publication_id = Q.event_id;
- checkpoints and unresolved_dispatches unchanged;
- pending_primary = plan.pending_primary, plus `((Q.event_id, 0),)` iff Q has PROTECT_FILL (impossible while §2.10 is in force).

Full dataclass equality is used, as at U:STORE:1202-1206. Mutant control included.

**In-FULL segments.** Read-only segments only, closed before appends (§2.7; M4-6). Never a budget around the FULL; `transaction()` refuses that anyway (bee:conn:776-779).

**Checkpoints, only where no statement runs between them** (lesson 46; each mutant is measured to bite before it is claimed):
- `_consume` after each `_transition_event` decode (U:STORE:2677-2678);
- `_verify_mirrors`/`_verify_changed` per compared row;
- `_rebuild` per decoded Saved;
- `check_primary_core_projection` per engine and per order;
- discharge and effect decode per row;
- `_check_primary_query` selector and fill loops;
- `_primary_observed_saved` per revision (c3:1-17);
- read-back expected-debt comparison per debt.

Loops whose per-item work is a `writer.query` are already checked by `query` (bee:conn:723, 729) and are not counted.

**Residual monolithic encodes.** These cannot take an internal checkpoint (pydantic or encoder single call): `graph.ledger()` + `TypeAdapter.dump_json` in capture_source (U:RISK:1640-1641), `restore_snapshot`, `encode_paper_root`, `AuditLog._verify_after` (Root). They are bounded by the M-COST measurement at production size, and listed.

**M-COST gate before S7.** At production history size, on x86 and the router: (open census + max keys × (plan + read + twin + FULL + full post-commit `_sync` + read-back) + finish census) < report_wait, with margin. Otherwise M-INC (incremental post-commit verification, measured as equivalent) lands before S7.

## 6. Decision 5: constructor
Unchanged. No deadline goes into constructor replay, and there is no store/runtime.py hunk. The new checkpoints are no-ops without a budget (bee:conn:639-649). M-CTOR measures large-history constructor replay and retirement only.

## 7. Decision 6: Source-owned lifecycle

### 7.1 State
`_RuntimeBinding` (U:PFS:299-323) gains:
- `primary: _PrimaryLifecycle | None`: slots and weakref; holds the runtime, receiver, caller task, H, funding cut and clock, the open census, state ∈ {OPEN, READY, HELD, FAULTED}, tasks, loans, results, failures and terminal;
- `s9_started: _S9Start | None`.

Both are registered in `_ECONOMIC_HOLDERS`.

### 7.2 Transitions (synchronous, at the existing fences, before any await)
- **open** requires all of:
  - the binding's runtime, loop and caller; `binding.task is None`;
  - primary None or terminal HELD (re-open after HELD is allowed; Q4);
  - `s9_started is None`;
  - no `initial_cuts`, `operating_*`, `has_pending` (P:1030-1036) or `economic.*`;
  - an authentic receiver issuer;
  - clock bundle `native_paper_market_bundle_values` with `_runtime`, `_repository` and `_clock` identical to the runtime, its started repository and `origin.clock` (the exact subset available before S9; c3:3-16).
  It then refreshes per key and captures and validates one funding cut (`_FUNDING` refresh, capture and validate, as at U:PFS:2935-2950), and sets OPEN.
- **verify** requires OPEN, the same caller, `now < H` and a key in the open census key set not yet processed.
- **finish:** §4. Any task error, failure, loan or cut left gives FAULTED and raises `NativePaperPrimaryStageError`, never HELD. Otherwise READY iff every key is VERIFIED and the fresh census has zero PRIMARY debt; else HELD. The census completes and the state is set with no await in between.
- **S9 entries** (restore_startup_state, restore_initial_state, restore_operating_state) refuse with their existing code `PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED` while primary is OPEN, HELD or FAULTED, or while tasks, loans or failures remain. UNOPENED passes (Root's stated form; base fixtures unchanged). The first admitted entry sets `s9_started` in the same synchronous block.
- **bind_entry** (U:PFS:844-884) refuses while OPEN, HELD or FAULTED.
- **quiesce** joins `primary.tasks` before the `economic is None` return (U:PFS:4458-4459) and raises if any remain.
- **close** revokes OPEN tasks and counts only tasks, loans and cuts as retained. HELD, READY and FAULTED are DATA.
- **Root's begin_stage** refuses while primary is OPEN (part of the Q5 hunk).

### 7.3 Per-key owned task (never raises; captures its error)
1. The synchronous fence (§7.2 verify) registers the task in `primary.tasks` before the first await.
2. `await resources.enter_async_context(repository.admission(PAPER))`.
3. The plan uses the existing two-call S9 pattern (U:PFS:3954-3977): `history = await _NATIVE_FLAT_HISTORY(paper)`, then `owner.run(_read_native_operating_recovery(..., deadline_ns=bound))`, then classify K.
4. Issue the loan, then call the original `query_order` through `_ReceiverReads` (§2.2). The loan retires synchronously when the read returns. There is no cancellation; the bound is the venue deadline.
5. `venue._lock` into resources, then the synchronous horizon and revocation recheck.
6. Twin: `_check_native_operating_recovery(..., protection=(plan.protection, bound))`, plus served equal to `chain.latest` (field identity), under budget.
7. Synchronous recheck, then issue the capture (`_NativePaperQueryInput`).
8. Synchronous recheck, then `commit_primary_query_async`.
9. Read-back census (§4, §5).
10. Finally: retire the loan, `_economic_barrier`, `resources.aclose()`, pop the task, `_release_closed_bindings` if closed. A failure here gives FAULTED.

**Read classification by producer boundary and exact type** (no message matching):
- VenueResult NOT_SENT `paper:deadline` (by value): READ_UNAVAILABLE.
- Not-found or another non-ACCEPTED result: QUERY_NO_NATIVE_FACTS.
- Corruption, one control each:
  - ToolError E14_*;
  - E2 ValueError (`E2_SCOPE_MISMATCH`, identity or quantity) raised from `apply_evidence`;
  - venue `_install` ValueErrors (bee:V:235-240) and `_genesis` ValueError;
  - adapters/paper/state.py:92-93's combined ValueError (left as Corruption unless its owner splits it).
- Stage error: InvalidCommit from the loan arm, StoreError, NativePaperFinancialUnavailableError and RepositoryConflictError from fences.

Because the loan clock is supplied, `capture_clock()` is not reached during the stage. "Clock unusable" is therefore not a class.

### 7.4 RECEIVER role extension (Root hunk in bee:PPS; exact inputs)
- **query_current(source, venue).** After the existing `_BINDINGS` loop finds no stage, it returns `source_module._primary_receiver_loan(source, venue)`. This is a Claude PFS synchronous function. It returns `_PrimaryReadLoan` only when all of these hold:
  - the current task is the lifecycle's registered task for this loan;
  - primary is OPEN and not revoked;
  - `loan.reads == 1`;
  - `venue is loan.venue`;
  - the venue is in `binding.venues`, with `binding.venue_inputs[id(venue)]` identical to its current inputs (the `_venue` predicate of U:PFS:4679-4700 without `_task`) and `_declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)`;
  - `venue.scope == loan.record.scope`;
  - `origin.clock.monotonic_ns() < loan.deadline_ns`.
- **query_latest.** Branch on `type(result) is source_module._PrimaryReadLoan`. The repository is `loan.repository` (captured at open as `runtime.require_started_repository()`, authenticated by the receiver issuer and `_runtime_capture(repository)[0] is runtime`). Capture before root and machine, then run `paper.owner.run(lambda w: [with w.read_budget(loan.check): method(paper, venue.scope)])`. Root and machine must be identical after. `loan.served` is set once.
- **query_install.** For a loan, inside the Writer callback: `_primary_receiver_loan_check(loan)`, `not writer.transaction_active`, `method(paper, scope) == saved` and field-equal to `loan.served`, then `venue._install(saved)`. This is expected unreachable (the venue's `_saved` already equals the head) and is pinned by a control.
- **Method allowlist.** Only `_ReceiverReads.order_by_client_id` runs inside a loan (`reads == 1`, the same counter idea as the protection stage at bee:PPS:1330-1341).
- **begin_stage** refuses while `source_module._primary_stage_open(source)`.
- **Clock.** The Claude PFS `market_operation_clock` (U:PFS:1004) returns `loan.clock = PaperOperationClock(cut.utc_ns, cut.mono_ns)` (the open's validated funding cut) when the current task holds a live loan for that venue. There are no venue port writes (c3:1-13, c3:3-11).
- **Rejected alternative (measured).** Setting `binding.task` to the stage task, as S9 does, would open every `_task`-gated Source operation with no method allowlist (M4-9).

## 8. Startup sequence (SVC `_start`, 04e:SVC:524-592)
1. `runtime.start` and `calibrate_adapter` are unchanged.
2. Then:
   - `receiver = NativePaperPrimaryReceiver(runtime)`;
   - `H = now + report_wait`, captured once;
   - `keys = await runtime.open_primary_stage(receiver, clock_bundle=self._clock, deadline_ns=H)`;
   - for each key: `await runtime.verify_primary_order(receiver, key)`;
   - `terminal = await runtime.finish_primary_stage(receiver)`.
3. **HELD:** `self._primary_held = terminal`; raise `NativePaperServicePrimaryDebtHeldError(terminal)`. The retained `_startup` re-raises the same object (04e:SVC:594-616). `_market` stays None. `retryable` and `protection_only` are DATA for Root's app.
4. **READY:** today's S9, activation, market and `bind_native_protection` (P:1449-1461), unchanged.
5. **Pristine:** zero keys, zero venue reads and zero writes. One census at open and one at finish.

## 9. OPEN items, not hidden
- The resting-order restart is S9's refusal (Q3); decision 1's criterion is OPEN.
- PROTECT_FILL closure rule (Q2).
- The pre-S9 protection step (Q4).
- The QUERY format and parser (Q1b).
- Non-PRIMARY events in MARKET windows (Q7).
- `INCIDENT, ADOPT, CHECK_EXCESS, TWO_STABLE_READS, FREEZE_ENTRY, QUARANTINE_ENTRY, CLOCK_RESYNC, INTENT_FAILED, HOLD_SYMBOL_LOCK` remain HELD `EXECUTOR_UNAVAILABLE`.

## 10. Mutants (each control shows one, RED)
- STREAM accepted in the QUERY prepare.
- H1 FILL dropped for QUERY FILLED.
- First-match selector.
- Nine-field comparison.
- VERIFY discharged without a verified later Q.
- KEEP debt closed.
- RAM-only fill dedup.
- Skip of an AlgoEvent accepted.
- Host not rechecked.
- Reception unregistered.
- `_source` install skipped.
- ROLLED_BACK on a COMMIT error.
- Classification under an expired horizon.
- Receipt classified UNKNOWN.
- READY with PROTECT_FILL debt.
- S9 allowed while HELD.
- Open after S9 started.
- HELD counted as retained.
- Loan reaches another method.
- Outer budget around the census.
- `_consume` checkpoint removed: measured to bite.

## 11. Measurements still required (Linux, unless host DATA is enough)
- **M-P4:** second-SUBMIT join.
- **M-GTX:** GTX/IOC intake and effects.
- **M-MKT:** `_MarketOperation.phase.physical` after the FULL; head equals the host; projection on a MARKET Saved.
- **M-CLOCK:** the funding cut is capturable at the stage point after bootstrap and calibrate; `restore_engine` accepts the cut clock.
- **M-PROJ:** the selector equals `_find_order` on genuine Saves.
- **M-BOOT:** the cross-boot watermark.
- **M-COST:** the gate in §5.
- **M-INC.**
- **M-CTOR.**
- **M-ROOT:** no root replacement during the stage.
