# Reserve-only memory API draft

Cache-only proposal after rereading `atomic-memory-contract.json/.md`. Root adopted **reserve-only or explicitly unchanged ledger** for the first implementation slice. No source/test implementation, tests, Git, Docker, sync or router action occurred. Read-input pins are in the JSON; v2 source remains separately owned and unaccepted by this draft.

The repository stores one committed initial evaluation per intent. It is not a full RiskGate/recheck/lifecycle implementation. All public objects are detached and revalidated: frozen dataclasses/Pydantic do not make caller graphs safe.

## Concrete types

These are proposed signatures, not source code or a new durable codec. Every field is explicit, including optional None values.

| Type | Fields using existing domain models |
|---|---|
| `EvaluationRequest` | `intent: TradeIntent` |
| `AdmissionStamp` | `book: RiskBook`, `revision: Count`, `audit_head: Sha256Hex` |
| `BookSnapshot` | `stamp`, `states: tuple[RiskState,...]`, `ledger: ReservationLedger` |
| `ContextBinding` | `context_bytes: bytes`, `context_hash`, `release_sha256`, `record_hash` using existing Sha256Hex |
| `PreparedDecision` | `request`, `expected: AdmissionStamp`, `answer: GateAnswer`, `state_updates: tuple[RiskState,...]`, `records: tuple[AuditItem,...]`, `context: ContextBinding\|None`, `reservation_spec: ReservationSpec\|None`, `proposed_ledger: ReservationLedger` |
| `DecisionReceipt` | Original `request`, canonical `request_content: bytes`, `before/after` stamps, complete `answer/records/context`, all `states_after`, complete `ledger_after` |
| `CommitResult` | `Committed(receipt, duplicate: bool)` or `Stale(current: AdmissionStamp)` |
| `AnchoredDecision` | Independently committed H2/release, exact context bytes and final-record bytes |

`AuditItem` is only the existing RiskEventRecord/RiskStateRecord/RiskCheckRecord union. No new record kind. Private storage owns canonical existing intent/answer/audit/context bytes; typed outward receipt values are reconstructed/detached. Full H1 ledger stays a private reconstructed typed graph, preserving exact Fraction and all events/conflicts/witnesses/tombstones, with no new serialization.

Proposed methods:

```text
admission(book: RiskBook) -> AsyncContextManager[None]
read(book: RiskBook) -> BookSnapshot | None
lookup(request: EvaluationRequest) -> DecisionReceipt | None
commit(unit: PreparedDecision) -> CommitResult
load_context(record_hash: Sha256Hex) -> AnchoredDecision | None
is_durable() -> Literal[False]
```

One injected coordinator is shared by every related engine facade/venue. It owns book-wide admission leases and one all-books audit publication authority. Different memory objects/processes are distinct worlds. An unconfigured book stays absent; initialization never invents fresh/restored state. Each state is keyed by exact(book,RiskScope), with exactly one ledger per book.

## Request identity and exact retry

Root-adopted first-slice key: **(validated intent.book, validated intent.intent_id)**. This reuses the current deterministic ID (`risk_intent.py:753–770`) and needs no extra operation allocator. Content is the existing canonical bytes of the full revalidated TradeIntent, compared byte-for-byte with the existing encoder/normalization. No new monetary equivalence rule or hash primitive is introduced.

`lookup(request)` returns None only for absence in this live memory instance. Equal key/content returns the original detached receipt. Same key/different canonical intent is RequestConflict. A valid changed created_utc_ns is a useful direct control: it is outside the deterministic intent_key yet changes full request content.

`commit` checks committed key/content **before CAS**. Same original request returns its original receipt with duplicate=True even when a newly supplied candidate/stamp is stale. The new tentative candidate is discarded. Original answer, TTL, context, audit coordinates and revisions are never renewed. Different content conflicts. This is an original-result retry, not a claim that a historical approval is currently dispatchable.

The first slice has no RECHECK mutation namespace. A later application can read its original receipt as a prior, but must genuinely recheck raw gates/expiry/dependencies. New reservation IDs cannot duplicate an old intent. Fresh recheck replacement needs an explicit approved parent/transition contract; there is no replace/delete/all-symbol-exclusion shortcut here.

## Novel commit validation

1. Validate request/stamp/book and unique configured state scopes. Preserve every untouched sibling state. Revalidate complete GateAnswer; dry_run=True cannot commit.
2. Verify a nonempty batch of existing sealed records from the expected head, with transition/state records before the final RiskCheckRecord. Final intent/book/ID and exact verdict match request/answer; state records match their declared updates.
3. Executable entry/protection requires ContextBinding. Outside the short lock, validate exact v2 bytes/H2 and replay against the binding's release plus the final record's exact bytes; compare the complete answer. This proves consistency, not actual producer/build authenticity. None is allowed only for a nonexecutable/minimal ordinary record path and grants no full-v2 replay claim.
4. Entry approval requires a bound ReservationSpec; rejection/reduction/protection requires None. Validate existing identity/quantity/side/asset/TTL bindings. **Do not derive missing entry price/stop/margin in storage.** Their real factory remains separately assigned application work using existing family arithmetic.
5. Use the exact private base ledger for the expected revision. With None, proposed_ledger must equal the complete unchanged base. With a spec, call existing `reserve(base,spec)` and compare the **whole resulting typed graph** with proposed_ledger. A new entry requires a new nonfaulted reservation, not a duplicate-ID or conflict result. Arbitrary valid-looking ledger overwrite/delete is impossible through this API.
6. A novel executable increase cannot ignore current H1 pending/conflict admission obligation or projection failure. A reduction/rejection with unchanged ledger preserves unresolved native Fractions/holds without forcing Decimal projection. No per-order ACK is fabricated.
7. A memory store never accepts unsupported RESTORED durable-account admission authority. Real durable accounts stay UNRESTORED; ordinary copy/read never calls from_record/establish_restored or resets history from equity.

## CAS and linearization

Capture one coherent root and prepare reconstruction, validation, owned bytes, maps, private receipt and a separate detached return copy before the publication lock. Under the short shared lock recheck duplicate identity, expected book-wide revision, shared audit head and internal captured-root generation. There is no await, external read, evaluation, notification/callback or fallible post-publish receipt construction there.

A Stale result publishes nothing. Rebuild transition/context/final-record coordinates outside the lock and recollect/re-evaluate governing changes. Never patch only prev_hash. Success swaps one complete root containing audit/head, association, scoped states, reconstructed ledger and request/receipt index. Novel decisions advance admission revision once, including decisions with an unchanged ledger; H1 revision changes only as its existing reserve defines. Exact duplicates advance neither.

After the swap only return the already prepared result. Test lost response through an outer wrapper after actual commit: lookup must find the one original commitment. Do not introduce a failing hook after publication and then label it not committed. Process loss destroys memory lookup, so durable accounts remain UNRESTORED; absence after restart is no proof no send occurred.

Reductions bypass the long admission/collector lease and can try the same short audit authority. Actual application must preserve a valid reducing answer on normal audit failure and report/attempt its real safety channel. Short CAS alone proves neither financial budget enforcement nor bounded scheduling latency.

## Proof plan, no execution

The JSON specifies14 direct proof cases. Start with an actual complete approved R10/entry fixture and genuine matching own virtual guard/ceiling provenance; build its v2/context/cited record and truthful typed spec. Check complete answer and all unit components, not just flags. Then test exact retries after later head changes; valid same-ID/different-content conflict; shared-book and cross-book CAS independently; exact reconstructed-ledger mismatch; spec present iff entry; conservative pending hold; nested mutation/Fraction preservation; every pre-publication failure; an outer post-commit lost response; durable UNRESTORED; wrong independent associations; and read-only dry/feasibility behavior.

Negative controls must reach their direct comparison/error while a genuine positive remains valid. Schema/import errors or late CALC_FAILURE cannot stand in for identity/CAS/ledger failures. A later joint-cap test must actually run evaluator/verifier after recollection; CAS alone is not its oracle. No tests or broad verification were run for this draft.

## Narrow root decisions remaining

Root has adopted the intent-derived key/canonical-original-content/original-receipt-before-CAS rule. Remaining narrow decisions are final type/error names and source/test ownership, plus the separate ApprovedOrderIntent-to-ReservationSpec economics factory/binding owner before engine integration. Existing source has no such factory. Memory tests can inject truthful typed specimens without claiming the producer exists.

Recheck replacement, general outcome/flow/resume/lifecycle ingestion, complete ledger audit codec, value-bound source tokens, governed application budgets, P5 journals/outbox/recovery, guard coverage, settlement and measured release retention remain explicitly later. This draft introduces none of those capabilities.

Exact next handoff: root read/assign only the first reserve-only memory_store source/test slice. No implementation was authorized or started by this preparation. Root reports pure-v2 checkpoint c0d57709 and focused Linux181PASS23.43; no run was repeated here. The JSON pins the current replay source and unchanged predecessor contract. Financial binding, source value tokens/budgets, recheck replacement and actual safe-exit integration remain explicit debt.

Safety boundary: executable protection above means only the existing risk-increasing widening ApprovedProtectionIntent. A valid tightening/protective/close/reduce safety action must not wait for analytical entry/context/guard/ceiling collection, the entry lease, or success of this ordinary decision commit. It may use context=None for available ordinary audit; on failure the application preserves its valid reducing answer and reports/attempts its real safety channel. No durable emergency sink is fabricated here.
