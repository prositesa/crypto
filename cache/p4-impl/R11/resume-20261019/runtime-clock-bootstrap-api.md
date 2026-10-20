# Runtime clock bootstrap — proposal only

The implemented internal owner remains frozen. This proposes a later mandatory runtime composition; no current API is edited and no ENTRY authority is claimed. The JSON pins 17 exact actual sources/contracts and lists the whole future cutset.

The bootstrap cycle is avoidable. ReadClient (client173–220) can issue unsigned SERVER_TIME without exchange_now or a signer. BinanceMarketClient.fetch_server_time421–424 never invokes its exchange-time closure. Construct a fixed private provider first, create the repository/controller, then complete the market facade privately before any bundle escapes. No request or clock read occurs during construction.

## Concrete construction

1. Build shared transport/budgets and unsigned ReadClient. Its fixed invalidation callback is a private once-bound cell, which raises explicitly if somehow called before binding; it never no-ops.
2. Build stable private provider around raw settings/client/transport. Create SAME intended repository using required OwnedClockConfig with that provider and copied actual policy.
3. Bind actual controller once, build read-only exchange-time facade, BinanceMarketClient around SAME unsigned client/budgets, ONE RestRttWindow and ONE MeteredRest.
4. Complete private provider once-binding with that controller and exact metered facade. Sync path delegates the existing MarketRest/MeteredRest/RestTimeSource chain; adapter path uses actual _TimeProbe/raw session. This does not recurse: raw market time fetch never calls provider/exchange_now.
5. Expose only complete bundle and wire required HubParts/ClockSync/adapter facades. No public bind/rebind, source argument, imported estimator/history or owner=None fallback. On failure return no bundle and close only actual owned resources.

The provider reference is fixed in config. A private two-stage constructor is not a runtime source setter. The future actual financial app must use its SAME repository; an empty-book diagnostic owner cannot donate imported authority. Aggregate transport lifetime also needs an explicit factory owner so one facade cannot silently replace it behind another.

## Fixed lifecycle methods

Proposed BinanceClockService.refresh_once and refresh_round preserve current sync behavior: fixed metered raw time reads, existing no-warm-up/cold-request lifecycle. calibrate_adapter preserves adapter's optional kept session, discarded warm-up, actual per-round last_error and finally cleanup, returning existing public OffsetEstimate. estimate delegates actual owner; invalidate publishes owner FIRST, then mirrors, without waiting a measurement lease.

All measurement calls use the current controller's fixed AsyncTimeSource. A private task-local context can select its privately owned session/error holder, never a caller-supplied source. Check actual task identity as well as provider identity: a child inheriting ContextVar state must not borrow its parent's session. Different-task/direct use takes the fixed standalone sync path or rejects explicitly before I/O. A service measurement lease may serialize its own rounds; it does not delay invalidation.

Warm-up occurs only when a kept session exists, and its reading is not an attempted candidate. RATE_LIMITED raises original ExchangeReadError; another warm-up failure remains remembered and later request may open a connection. Controller helper timing still surrounds whole request/build/budget/parse. No session means old cold requests. Finally closes the actual session and resets context on every outcome; cleanup error propagates without rolling back any past install or competing control.

## Honest reports and preservation seams

Proposed OwnedClockRound fields are attempted, installed, stale_candidates, failed, rejected, stop and estimate. Stops are COMPLETE, SOURCE_ABORT, FAILURE_LIMIT, OWNER_CHANGED. Require attempted = installed + stale_candidates + failed + rejected. Warm-up is excluded. Existing sample_count/MAX_CONSECUTIVE_FAILURES/abort and rejected behavior stay exact. Actual stale stops with no retry. There is no accepted alias.

Legacy samples_accepted counters can count installs only. Separate stale/candidate and network/rejection causes. Never advance successful-round bookkeeping on stale-only work. Adapter no-candidate error recovery uses installed+stale_candidates==0, not installed==0, so valid stale measurement cannot revive an unrelated older warm-up error. Contention scheduling still needs root adoption; no new duration/default retry budget is selected.

Current owner CAS is per probe. This proposal does NOT detect every root change between completed probes; a subsequent fresh probe may capture a new root. If root wants round-wide/pre-attempt continuity, that requires an explicit later private actual-root orchestration seam. Comparing public view/hash/sequence is insufficient.

RTT is a concrete compatibility constraint. Current Hub's MeteredRest126–131 records successful time reads into quality's RestRttWindow. Adapter calibration currently does not. Factory must supply ONE exact wrapper/window to Hub and fixed sync provider, preserving error/diagnostic translation and recording once. Do not silently meter adapter warm-up, omit sync evidence, or double-wrap.

## Read facade and actual cutset

New concrete read-only OwnedExchangeTime provides estimate, corrected_utc_ns and signing_timestamp_ms with current formulas/read order/availability. Keep the later extra UTC read and integer signing floor. An offset alarm can be NO_TRADE yet signing-usable; this is no ENTRY-health rule.

MarketClient retains floor((U+offset)/MS), Hub retains floor(U/MS)+floor(offset/MS), both with current uncertainty ceiling. Preserve fractional/negative cases. Adapter's existing raw-host fallback remains diagnostic parsing behavior, never corrected quality UTC.

Later source claim must cover concrete clock_service plus actual ClockSync, HubParts/MarketHub, BinanceAdapter, market-client ExchangeNow constructor, both admin wiring factories and their callers. Existing ReadClient callback shape/signing protocol may remain if supplied actual owner facade. Keep MeteredRest byte-exact when moving construction suffices. No optional estimator|owner path qualifies as owned closure.

First proofs must cover bootstrap/no-I/O and required binding, real unsigned calibration then signed timestamp, exact client/budget/RTT identities, warm-up failure distinctions, stale accounting, actual task/session/cancellation ownership, no rollback, original read order/both floors, and every real writer routing to SAME root.

Full69 including P01–P18, StageA/barclock source association, governing source hooks, corrected quality judgment UTC and trusted final native publication observation remain missing. This is design-only, no product imports/tests/network/Docker/Git/sync/router.

