# Proposed atomic Phase4 memory repository

Preparation only, same R11 task. No source/test implementation, test run, Docker, Git, sync or router action. Exact read-input pins are in the JSON. The independently owned v2 source remains work in progress; its eventual frozen API needs comparison. Root's later HANDOFF/readme/annex edits are not part of these pins or a claimed source freeze.

The smallest useful unit is **one compare-and-publish root** containing exact context bytes and final cited audit records, scoped RiskState, one book-wide ReservationLedger and ID/content receipts. It is labelled **Phase4 memory sink; durable store is Phase5**, reports `is_durable=False`, and cannot establish restored history for an actual durable account.

## Existing contracts and precise gaps

`risk_ports.py:238/278` separates book-only save from one-record audit append. Existing test fakes (`fakes.py:155/192`) alias mutable caller graphs. Neither offers immutable snapshots or atomic cross-port publication. `RiskState:360` owns `(book,RiskScope)` history; `ReservationLedger:200` owns exactly one ledger per book. A shared book state slot overwrites venue history, while separate venue/aggregate ledgers duplicate commitments.

`risk_state.transition_records:1157` already builds ordered sealed records. `from_record:1110` promotes a non-UNRESTORED status to RESTORED, so copying memory must not invoke it. Existing SQLite `WriterConnection.transaction:386` supplies BEGIN IMMEDIATE/rollback, but source has no R11 risk repository. P5 E4 (`.cache/p5-design/PLAN.md:1155`) owns the later migrations, risk tables, journal/outbox and durable implementation; SQLite infrastructure alone is not that integration.

## Minimal API and ownership

One composition-created repository/coordinator is shared by every engine facade/venue using the same account world. It owns book admission leases and one shared audit publication root/lock. Different memory objects/processes are different worlds, not coordinated accounts.

| Proposed method | Contract |
|---|---|
| `admission(book)` | Shared async entry lease across venues/instances; reductions bypass the long collector lease. |
| `read(book)` | Detached admission revision, scoped states, exactly one ledger and shared audit head from one root; missing stays missing. |
| `lookup(operation_id)` | Detached committed receipt or explicit absence; compare original request content. An old result still needs normal dispatch recheck. |
| `commit(prepared_unit)` | Synchronous compare-and-publish; committed receipt or explicit conflict/indeterminate error. No external await/callback under publication lock. |
| `load_context(record_hash)` | Independently retained expected H2/release plus exact context/final-record bytes, not references recomputed from the found blob. |
| `is_durable()` | Always False. |

Leave legacy protocols unchanged. A reader facade may bind one immutable scope and validate it on load. Independent legacy save/append cannot remain approved-effect write bypasses; those separate calls do not become transactional by wrapping their names.

A prepared unit carries one book and explicit operation/request identity; expected **book-wide admission revision** plus **shared audit head**; ordered existing sealed records; context/final-record association; complete replacement values for declared scope slots; one complete proposed H1 ledger; ID/content indexes and full result receipt. H1 `ledger.revision` remains its distinct lifecycle revision. No authority, money value, source default or ID generator is invented.

## Ordered publication

1. New risk takes the shared book admission lease. Read every book commitment and exact scope states; collect original sources outside the short audit lock. A valid reduction uses its minimal owned-position path without waiting for entry collection.
2. On detached copies run actual state/kernel transitions, evaluate and independent verification. Application must freeze governing source values/tokens and enforce its real budget. Memory CAS does not freeze exchanges or check a cap.
3. From the observed head build existing transition records, then v2 context/cited final record using their actual predecessor/time, outside the global lock. Keep H2 → final-record H → independent association acyclic.
4. Revalidate/detach every component and construct the replacement root before publication. All fallible component work stays here.
5. Under one short shared publication lock, check committed operation key/content, expected book revision and shared head/internal root generation. No await, source read, evaluate, callback, notification or failure hook under this lock.
6. A mismatch publishes nothing. Rebuild coordinates/context/record outside the lock; recollect/re-evaluate governing changes. Patching only an old record's prev_hash leaves the context stale.
7. Swap the entire private root once: audit/head, associations, scoped states, ledger and IDs/receipt. Only then return executable success from that receipt. Every normal writer/book on this chain uses this authority, including reduction audit and later lifecycle callbacks.

A short lock alone does not promise reduction latency when application CPU monopolizes its event loop. Governed scheduling/retry/time budgets need actual application proof; this contract invents no numeric limit.

## Detached snapshots and Fractions

Frozen Pydantic does not freeze nested dictionaries; model_copy bypasses checks. Existing H1 tests (`test_reservations.py:486`) also forge dataclass/Fraction internals. Do not install caller handles or return internal handles. Preserve canonical context/answer/audit bytes with existing codecs. Reconstruct state from detached fields without changing restoration status. Reconstruct/revalidate the complete existing H1 typed graph, including fresh strict Fraction components, event ordering, originals and every witness/prefix/conflict.

H1 quantities require nonnegative reduced Fraction, strict integer numerator/denominator, positive denominator and the existing1024bit work bound (`risk_reservations.py:293`). `plain` supports neither Fraction nor these dataclasses (`risk_records.py:87`). Memory keeps typed values, not a new wire codec. No float/pickle/string trick, rounding or reuse of state.Rational as an unreviewed H1 format. Internal1/3 remains exact and its existing Decimal projection fails explicitly (`:722`, tests`:515`). Full original margin remains held whenever retained units are nonzero.

## Retries and failures

One operation key names one frozen effect. Exact committed retry returns one original receipt/batch/reservation without ID/revision growth. Different complete content under that key conflicts, never overwrites. An additional `(book,intent_id)` admission index prevents a fresh reservation ID from duplicating an entry; H1 itself deduplicates reservation_id. Recheck needs explicit parent/old-reservation identity and a separately approved replacement transition, not all-symbol removal.

Preserve H1 `(reservation_id,kind,event_id)` semantics. Exact event duplicates are no-ops; different content stays as its conservative conflict transition/full hold/block. State outcomes_seen alone cannot detect changed historical content (`risk_state.py:607`); original outcome/flow/resume content witnesses belong in the atomic index.

Dry-run reads detached snapshots only: no commit/allocator/audit/context/index/expiry/history mutation.

Every pre-publication failure leaves the whole old root unchanged. After the swap, lost response/cancellation is committed or indeterminate, never definitely not committed. Same-key lookup retains commitments; unknown response cannot free exposure or allocate a second reservation. On process loss memory lookup disappears, and an actual durable account stays UNRESTORED pending real P5 recovery. An empty memory ledger is not evidence no send happened. Memory must reject unsupported RESTORED durable-account baseline publication rather than silently rewrite state or accept a checksum as authority. Actual durable accounts stay UNRESTORED; historical contexts are evidence, not permission to admit.

Entry audit/context/state failure returns no executable success and uses existing governed fault mapping. A valid reduction retains its reducing answer despite normal audit failure and separately reports/attempts the real P5 safety channel. Memory does not invent a successful normal commit or durable EmergencyJournal.

## Kernel preservation and unresolved decisions

Current H1 holds fullN/fullmargin through dispatch/UNKNOWN/fill. Only consistent terminal ends the unfilled part; terminal q>0 still holds q/fullmargin pending real reconciliation. There is no accepted guard-ACK, transfer or settlement API. `blocks_new_increases` must be enforced by the application because guard accounting skips dispatched reservations (`risk_evaluate.py:1935`). Historical application-design line85's fill-transfer goal is future work, not current release permission.

Root must approve concrete unit/receipt/error types and file ownership after v2; define operation/recheck ID and replacement policy; supply value-bound source tokens and measured application budgets; and retain actual release artifacts/independent associations. An opaque hash equality authenticates neither producer nor executing release.

One genuine schema boundary remains: current state/check/event record types do not encode the full H1 Fraction/event/conflict graph. The minimal memory root/index retains that exact typed graph atomically, and entry creation binds its check record's reservation ID, but this is **not audit-only ledger reconstruction**. Standalone lifecycle audit linkage and a future P5 ledger codec need explicit review. No new record kind or normalization is invented to imply the debt is solved. P5 tx1/outbox, emergency durability, guard coverage, fill transfer and virtual settlement remain separate.

Later authorized tests should show shared-book stale-answer CAS, cross-book shared-head CAS, scope separation, no nested aliasing, all-or-none pre-swap failures, exactly one post-swap retry hold, conflicting-ID preservation, TTL-immune UNKNOWN, exact fraction/full margin, reduction bypass, durable UNRESTORED and wrong/orphan association refusal. A joint-cap test must use actual evaluator/verifier after retry; CAS alone is no financial oracle. None was executed for this proposal.
