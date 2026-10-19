# Internal owned clock on the existing memory root — proposal only

The proposed next slice puts a real private clock snapshot on `MemoryRiskRepository._Root`, using its existing `_publication` lock and newly available noninstall probe. It does not connect the actual Hub/adapter writers yet, and it cannot authorize ENTRY. All current financial behavior remains a captured-budget component. The companion JSON pins 23 exact existing sources/contracts and lists the later writer cutset separately.

Root explicitly chose **strict whole-root CAS** for the first implementation. The initial child-only CAS draft is preserved byte-for-byte under `owned-clock-controller-history/first-child-cas-draft-3f85d9c7cfd9.json` (SHA256 `3f85d9c7cfd93014821615a9674aa3dc388949f088831d4b4ef2f6aa951532f6`). Child-only comparison with latest-financial composition is deferred. No implementation or runtime result is claimed by this document.

## Required construction and concrete ownership

```python
OwnedClockConfig(*, source: VenueId, policy: ClockOffsetPolicy,
                 clock: Clock, time_source: AsyncTimeSource)

MemoryRiskRepository(*, states: tuple[RiskState, ...],
                     ledgers: tuple[ReservationLedger, ...],
                     clock_config: OwnedClockConfig)
```

Every config field is required. There is no `owner=None`, imported estimator/history, raw-sample import, `require_sources` flag or second admission method. The repository strictly detaches the complete ORIGINAL policy before creating its own new private prober. Exact native fields, including stored default values, are checked before public reconstruction; deleting a field must never repair it from a default. The configured clock/time-source references are actual composition collaborators, fixed for this first slice. They are not source-authentication proofs and are not accepted again per operation.

Construction performs no time or network reads. The private snapshot starts with no samples and `invalidated=False`, matching actual estimator initialization. Explicit `states=(), ledgers=()` is legal and honest for a clock-only diagnostic host; it creates no financial book or risk engine. Policy/source/provider replacement is unsupported in this slice.

The proposed source cut is `memory_store.py` plus new `trader/risk/clock_source.py`. The latter contains the required config and detached view/result DTOs. `memory_store.py` owns private `_OwnedClock`, root integration and `OwnedClockController`; the controller holds its actual repository, avoiding an injected publisher callback or circular import. There is no supported standalone controller constructor. Public DTO construction is inspection only and grants no install authority.

```python
ClockSourceView(source: VenueId, snapshot: ClockOffsetSnapshot)
ClockProbeInstalled(sample: OffsetSample, view: ClockSourceView)
ClockInstallStale(sample: OffsetSample)

repo.clock_source() -> OwnedClockController
controller.capture() -> ClockSourceView
controller.estimate() -> OffsetEstimate
async controller.probe_once() -> ClockProbeInstalled | ClockInstallStale
controller.invalidate() -> ClockSourceView
```

`capture` uses the existing locked root capture, then strictly detaches outside the lock and reads no time. `estimate` captures the private child, then preserves the existing mono-then-UTC read order and public snapshot projection outside the lock. It is a projection of that captured history, not a freshness lease. No mutable policy, sample, snapshot or prober alias escapes. Two repositories supplied the same collaborators still have independent histories/probers. Reflection is not a Python security boundary.

## Candidate install and nondroppable invalidation

For `probe_once`, capture the actual WHOLE predecessor root under `_publication`, then run the configured noninstall async probe off-lock. Build a fully detached sample, the next retained sample tuple (exact existing `sample_count` retention), private snapshot and complete candidate root outside the lock. Carry all predecessor financial/audit/context references. Also prepare distinct installed/stale public results before entering the lock.

The candidate critical section is only: compare `self._root is predecessor`, then either return the prebuilt `ClockInstallStale` or swap the prebuilt candidate pointer. Any actual financial, audit or clock publication during the await invalidates the candidate. No automatic rebase/retry or default retry budget exists. A valid but unpublished sample earns no installed/accepted credit. Clock/provider calls, projection, model reconstruction, codecs, graph copies and return construction stay outside the lock.

For `invalidate`, prepare an empty `invalidated=True` clock child and detached return off-lock. Under the SAME lock, take the LATEST financial root and allocate only one native fixed-field `_Root` shell carrying those latest financial/audit/context references plus the new child; then swap once. This explicit bounded construction has no graph traversal, callback, model validator or I/O. A financial commit cannot cause a known invalidation to return STALE and disappear. Every invalidation creates fresh root/child identity, even when already invalidated. If the small pre-swap allocation fails, propagate failure and never report completed invalidation.

Every financial `_prepare` root must carry `base.clock`; the existing financial whole-root CAS then detects clock changes even if the public financial stamp is unchanged. Exact committed duplicate recovery remains before new time/source work. Safety reductions retain their existing no-entry-lease/no-collector path. Actual competing changes are never rolled back after a probe/copy failure or cancellation. This slice changes no financial limits, cash semantics, record seals, V2 bytes or durability status.

Malformed new config raises `ValueError`/`TypeError`; existing financial errors retain their meaning. Physical `TimeSourceError`, `SampleRejectedError` and cancellation propagate honestly. No facade adds a broad failure-to-success conversion.

## Exact current constructor migration

All eight existing repository calls are in tests; no current production constructor has been found:

| File | Current line / case |
|---|---|
| `tests/unit/risk/test_memory_store.py` | 81 shared helper; 491 latched seed; 579 two scopes; 751 multiple books; 784 durable; 792 unsupported durable |
| `tests/unit/risk/test_cash_memory.py` | 355 cross-book head |
| `tests/unit/risk/test_memory_publication_capture.py` | 258 competing commit |

Each must supply explicit policy/source, ManualClock and an explicit unavailable/scripted async source. Do not preinstall fake freshness. At line792 the config must be present so the original unsupported-restoration error is exercised rather than a missing-argument TypeError. Existing captured-budget positives remain genuine economic fixtures and do not become current application admission claims.

## Separate future writer closure

Actual runtime closure needs a later explicit claim over `marketdata/clock_sync.py`, `marketdata/session.py` (`HubParts.estimator` included), Binance adapter construction/signing callback/warm-up/time reads, `binance/market_client.py`, both real admin wiring modules and their actual callers. A wrapper around today's externally aliased estimator is insufficient. Actual composition must require the SAME controller/repository; an optional `estimator | owner` fallback cannot establish all-writer closure. A separate empty-book diagnostic repository cannot supply imported authority to a future financial repository.

Keep the Hub's legacy split-floor expression distinct from the market client's proper `floor((U+offset)/MS)`; this prerequisite changes neither. Actual legacy quality judgment corrected UTC remains unavailable. Full governing source hooks, StageA/time associations, 69 temporal categories including P01–P18, concrete final native clock observation and mandatory SAME-commit admission binding remain later work.

Future ClockSync wiring needs a new honest report, not a fabricated `RoundReport.accepted`: `OwnedClockRound(attempted, installed, stale_candidates, failed, rejected, stop, estimate)` with `stop=COMPLETE|SOURCE_ABORT|OWNER_CHANGED`. Require `attempted = installed + stale_candidates + failed + rejected`; `candidates = installed + stale_candidates`. A pre-attempt owner-change stop has no phantom attempt. Only installs advance accepted/success counters. STALE is not a network error. Proposed reuse of existing failed-attempt backoff durations for owner contention is a future engineering choice requiring explicit adoption, not part of this internal claim.

## First meaningful proof cases and limits

The future focused tests should prove actual configured measurement/install; book-publication-during-probe STALE; invalidate-during-probe STALE without resurrection; repeated equal invalidation ABA resistance; invalidation preserving the latest genuine financial/audit root; clock-install-during-financial-prepare financial STALE; off-lock copies/returns with deterministic real-lock handshakes; cancellation/error retaining concurrent changes; strict complete policy and full outward detachment; explicit empty books; and unchanged duplicate/minimal-exit behavior. New runtime round counters and all-writer hooks wait for their separate claim.

This is cache-only source-read preparation. No product import, tests, network, Docker, Git, sync or router action was performed for this draft. Root must adopt exact types/ownership and complete its normal claim/sync before implementation.
