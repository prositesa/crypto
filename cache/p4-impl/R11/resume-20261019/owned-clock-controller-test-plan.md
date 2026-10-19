# Internal owned-clock test implications — read-only plan

The finite API `daacf6c6` / `0ed320d5` has no additional design blocker for this limited prerequisite. It still needs root adoption and the next synchronized claim. No implementation, product import or test ran for this plan. All current source/test files remain frozen.

The essential distinction is strict **whole-root candidate CAS** versus **latest-root invalidation**. A real book, audit or clock publication while a probe awaits makes its valid sample `ClockInstallStale`; it is never automatically rebased or counted installed. Invalidation alone builds one bounded shell from the latest financial references under the same publication lock, so an unrelated book cannot drop a known invalidation.

## Eight constructor migrations

Current literal calls are all in tests; none is a production composition. Add required `clock_config` at these exact existing sites, preserving their financial fixtures and original failure targets:

| File | Current lines | Required preservation |
| --- | --- | --- |
| `tests/unit/risk/test_memory_store.py` | 81 | Shared helper: explicit policy/source/clock, empty owned history; no fake freshness. |
| Same | 491 | Original local-state CAS refusal. |
| Same | 579 | Two real scopes and sibling history. |
| Same | 751 | Genuine two-book shared-head race. |
| Same | 784 | UNRESTORED seed and nondurable repository. |
| Same | 792 | Valid config first, then original `InvalidCommit` for unsupported RESTORED baseline; missing-argument failure is not equivalent. |
| `tests/unit/risk/test_cash_memory.py` | 355 | Actual cash/context/H1 proof and cross-book CAS. |
| `tests/unit/risk/test_memory_publication_capture.py` | 258 | Actual cross-book reducing winner and complete winner-root preservation. |

A future test helper may explicitly construct `OwnedClockConfig` with exact `VenueId`, an ordinary complete `ClockOffsetPolicy`, `ManualClock` and a controlled unavailable async source. This is test composition, not a product default. The constructor reads no clock/provider and accepts no estimator/history/snapshot import. Existing captured-budget positives remain component proofs, not current application ENTRY permission. Historical ignored diagnostic scripts keep their old source pins.

## Smallest meaningful control set

The companion JSON defines OC01–OC15 and exact setup/assertions. The controls use real public controller methods, genuine existing `_unit`/`_close` financial fixtures, and the actual root solely for identity/full-state observation. They never fabricate a private root, sample authority or financial approval.

1. Prove explicit required construction, no reads, empty initial history, strict original complete policy and native types. A normal default-created policy is valid even when `model_fields_set` is partial. Missing original defaults, including paired erasure, cannot be silently repaired. Mutate the actual consumed policy graph after any earlier valid wrapper so the target boundary is exercised.
2. Measure real configured async probes and independently compute each sample from observed M0/U0/source/U1/M1 integer readings. Sequential successes preserve exactly the last configured `sample_count`; no raw sample can be submitted back. A custom await checkpoint permits actual coroutine suspension/cancellation without Windows event-loop setup.
3. Prove `capture` has no time read and `estimate` uses mono then UTC with existing public snapshot projection/current U+offset semantics. Actual providers, strict-copy hooks and projection run after the same lock is released. Historical results stay historical if a genuine later control occurs during copying.
4. Suspend a probe, commit a real book update, then finish the sample: return stale with exact measured data, preserve the winner root, every configured book, audit, receipt, context, H1 and cash, and make no retry. In the reverse order, pause real financial preparation, install a clock sample and require financial `Stale` even if public book revision/head did not change.
5. Invalidate during an awaited probe; finishing, cancelling or failing the old probe must not restore old samples. Repeated equal invalidations and genuine equal-value ABA sequences change actual identities. Test invalidation against a real latest financial publication in both race orders; it cannot generic-stale-drop or erase the winner.
6. Race two actual configured probes from one predecessor: at most one installs, the other is stale; no invented serialization or retry. Each sample is checked against its own actual readings.
7. Inject original source errors, rejected samples, cancellation, strict-copy and return-construction failures before publication. Preserve exact errors and genuine competing roots. A delegated native root-shell allocation failure during invalidation must report failure without a store or fake success. Choose hooks from the coherent actual source, not an assumed unused serializer.
8. Attack caller policy and outward nested sample/snapshot graphs on fresh fixtures. Two repositories sharing collaborators must retain independent histories/probers. A delegated real prober-constructor observation may substantiate that its deque is not Root authority; an unrelated estimator alone would be a weak control.
9. After real commit, invalidate or suspend a probe and recover the exact duplicate with time/source/preparation bombs; original bytes and TTL remain. A genuine minimal CLOSE bypasses entry lease/cash/probe/fresh-time dependencies and preserves the latest clock. It still obeys whole-root financial CAS when prepared before a competing publication.

Real-lock tests delegate the exact `_publication` Lock, use bounded handshakes and release/join in `finally`. Forbidden callbacks use `acquire(False)` so a bad-under-lock variant fails rather than deadlocks. Candidate publication permits only identity check and prebuilt pointer swap. Invalidation permits one native fixed-field shell under lock, not graph/model/codec/provider work. Final financial duplicate copying is already outside the lock in the actual source; that existing behavior is preserved.

## Focused verification after a later claim

Suggested new module is `tests/unit/risk/test_owned_clock.py`; its exact assignment remains root-owned. The coherent future run should cover it plus the three constructor-affected existing modules. Do not repeat the accepted 319-clock catalogue. Root should preserve first drafts, real static findings, exact source/test pins and peer reviews before one focused Windows run and one composed Linux run. The existing single Proactor debt, if still applicable, must be explicitly measured as the sole Windows deselection and included on Linux; manual-coroutine cases add no new skips.

The detailed references are current memory source `e08e883a` (root232, capture915, commit972, prepare1013), clock `4991e63c` (policy299, snapshot436, noninstall857/867, native probe938), and actual fixture modules `4fab804f`, `a4d5e84a`, `fe694336`. The companion read proof checks all 23 API pins without importing project code.

This prerequisite does not wire ClockSync, HubParts, Binance/admin producers or signing mirrors. It supplies no source authentication, corrected quality judgment UTC, complete69/prelude coordinator, governed current ENTRY, dispatch or durability/recovery authority. Those are later concrete claims, not optional test flags or partial certificates.
