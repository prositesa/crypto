# Concrete source owner and collector seam — proposal only

This is a read-only continuation of the adopted source-read v4 contract. No source, tests, Git, router or existing memory were changed. It proposes ownership for future claims; it does not adopt a new judgment-time convention or grant ENTRY.

The smallest useful next source change is an actual original-quality publication association and a single immutable quality batch. It must preserve unavailable UTC explicitly. An opaque generation wrapper around the current ports would leave the original value and check-to-publish gaps open.

## The actual producer gap

`VerdictPublisher.run_pass` takes its judgment monotonic M0 at publisher.py361. It calls the estimator later at401, then reads host UTC at405. The existing `PassResult`, `SymbolVerdict` and `GlobalVerdict` keep only M0. The later host reading cannot be renamed the exact original UTC of M0, especially after a preemption or wall-clock step. Capturing raw U405 and the actual estimate improves evidence but does not recover that association. A legacy pass therefore has unavailable original judgment UTC for the proposed collector. `SymbolQuality.of` and `GlobalQuality.of` accept a caller-provided UTC scalar; they do not establish its provenance.

Keep the legacy Phase3 `host_ms + offset//MS` calculation separate. It is not generally `floor((U+offset)/MS)`, and this preparatory proposal does not rewrite it. The latter remains the adopted future StageA bridge, from the start of the actual evaluation.

A possible **new**, root-adopted producer convention is to freeze the actual quality input facts first, retain a native M0/U/M1 read, and evaluate the new pass at original M1 while retaining U as its original UTC observation. Those remain two original observations, never a claim of simultaneity. This requires an explicit judgment-time contract, original monotonic-age obligations, and delayed/preempted exact-boundary tests. It is not adopted here. Until that semantic decision is justified, the producer exposes unavailable UTC and ENTRY stays closed; collection cannot substitute now, current offset history, or an anchored-only formula.

## Proposed value path

The JSON gives exact proposed fields and method boundaries. `OriginalQualityJudgment` retains original evaluation mono, optional raw bracket/snapshot, optional original UTC, and a typed association status. `JudgedInstrument` retains the original listing's `InstrumentKey` with its actual verdict; a later listing lookup cannot supply a venue for an old bare symbol. `QualityPublication` holds the whole symbol/global pass in one immutable leaf. Directly constructed DTOs remain untrusted.

At present state.py733/734 separately replace symbol and global verdicts, while view.py-equivalent methods at state.py781–813 capture them independently and can synthesize a new UNKNOWN. Such a fallback cannot renew an old judgment. The new actual producer and read facade must share one batch pointer. Disconnect, exclusion and invalidation must publish a governing closure, including quality invalidation, through the owner before a novel increase can linearize.

`ClockSync` currently calls estimator record/invalidate directly; asynchronous measurement installs a sample before returning. A post-return callback cannot close that race. Actual probing and sample validation occur off-lock; the owner must install the accepted snapshot or invalidation under the same publication authority. The configured composition must have no other estimator writer. Existing public snapshot/project/bracket/plan arithmetic is reusable outside the lock and does not authenticate that writer.

## Same repository root, not another lock

Extend the actual private root and `_publication` in `MemoryRiskRepository`. Its read/lookup/load_context and initial commit pointer capture currently do not take that lock. All governed writers and all public pointer captures must use it; expensive validation, graph copying, derive/evaluate/verify, codecs, V2/StageA/spec/cash and candidate maps stay outside.

The actual future engine accepts the original intent, not a caller's RiskInputs, approved answer or public source token. Its private collector keeps the actual configured producer leaves, repository/book/head predecessor, original bars/BarClock/method, and actual P01–P18 invocation evidence. The public capture is detached inspection only. A request hash, generation or externally supplied graph is not that private association.

Novel increases must use the SAME mandatory commit boundary. A second commit method or optional source-aware flag would leave a bypass. The existing raw PreparedDecision path needs explicit migration: it cannot confer current source authority without the internally produced complete association. This does not add a dependency to an authentic minimal reduction, and exact already-committed retries return the original receipt before any new source or time read.

Ordinary market observations retain their original values and timestamps; every tick need not be a governing event. Permission stops, listing exclusions, disconnects, reconciliation/working changes, clock invalidation and quality closure do govern. A-to-B-to-A still changes the actual predecessor. If ordinary observations update the shared root while heavy preparation runs, the install must not overwrite newer leaves. A safe initial implementation may refuse changed roots; useful later composition can preserve the current observation leaf in a bounded root shell after the exact governing/book/head checks, with direct lost-update tests. There is no generic revision exemption.

Final publication remains the v4 protocol: under the same lock, duplicate first; actual predecessor/book/head checks; trusted concrete M0/U/M1; complete compiled scalar predicates; bounded immutable observation/link binding; one root swap. No estimator/project/bracket/codec/model/provider callback under that lock. A clock-only match does not replace the complete 69-category/conditional P evidence. Category count is not runtime clause-count bound.

## PAPER is not an existing full producer

The actual pure `paper_guard_snapshot` returns GuardFacts and matching GuardOrigin from a non-LIVE PaperAccount. Its doc explicitly distinguishes that ledger's semantics from RiskInputs.accounts. `AccountReader` is a protocol, and PaperBroker is a Phase13 stub. Therefore passing independently supplied AccountState and PaperAccount DTOs to an owner cannot establish one financial ledger.

A future concrete virtual producer must own the common ledger and produce the full AccountState plus PaperAccount/guard projection from that same private state. It must preserve explicit modes, reconciliation, pools, held/working commitments, separate E_mark versus E_v histories, original source times, canary provenance and all actual fees/funding/settlement operands. No LIVE balance/latch import, zero-account filling, synthetic restoration or new economic formula is proposed. Missing actual producer support remains unavailable. Memory stays nondurable; actual durable accounts remain UNRESTORED. P5 recovery, OMS, dispatch, settlement and lifecycle remain their own work.

## Finite next claims and proofs

1. Actual quality-original association plus one immutable batch read, with unavailable legacy UTC and immediate governed invalidation. No entry method or partial profile in this slice.
2. Same-root source ownership and actual ClockSync candidate-install hooks, locked captures, mandatory raw commit migration and real race/failure controls.
3. Concrete private virtual-account producer, complete collector/prelude/temporal composition, then actual engine methods and their honest failure/audit behavior. No usable ENTRY is claimed before these dependencies are complete.

The JSON lists exact proposed files and ten edge proofs. Required negatives include preemption between M0 and U405, wall steps and historical conversion, torn symbol/global publication, disconnect or clock sample during preparation, A–B–A controls, independently inconsistent virtual DTOs, lost observation updates and duplicate-first behavior. No threshold, retry budget, new authorization, source codec or monetary rule is invented.

The immediate root decisions are the **new** original quality-time convention and its exact dual-time semantics, actual producer ownership/invalidation wiring, and the concrete virtual-ledger producer scope. These are genuine missing support, not a reason to stamp a PASS or route a raw external source around the owner.
