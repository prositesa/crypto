# Finite additive clock-service API v2 — proposal, not adoption

This supersedes only the unresolved executable details of draft380d/649d; that first pair remains untouched. Current owned-clock sources remain frozen. The next proposed claim is exactly TWO NEW sources: trader_domain/clock_service.py and trader/admin/ctl/clock_service.py, plus NEW tests/unit/ctl/test_clock_service.py. No existing writer constructor is changed yet; current runtime remains outside this new composition until its later claimed migration.

## Exact boundary

L0 declares ClockRefreshResult.INSTALLED|STALE; OwnedRoundStop.COMPLETE|SOURCE_ABORT|FAILURE_LIMIT|OWNER_CHANGED; required frozen OwnedClockRound(attempted, installed, stale_candidates, failed, rejected, stop, estimate). Counts are native nonnegative integers and sum exactly. There is no accepted alias or sample/view import authority.

L0 OwnedExchangeTime is a Protocol with estimate()->OffsetEstimate, corrected_utc_ns()->int and signing_timestamp_ms()->int. It structurally satisfies the existing core ExchangeTimeSource protocol without importing it into L0. L0 OwnedClockService requires source, detached policy, exchange_time, estimate, invalidate and async refresh_once()->ClockRefreshResult, refresh_round()->OwnedClockRound, calibrate_adapter()->OffsetEstimate. Concrete code maps actual risk DTOs to the enum; neither L0 nor marketdata imports trader.risk, even under TYPE_CHECKING.

Public native constructor is BinanceClockBundle(*, settings:BinanceReadSettings, transport:HttpTransport, clock:Clock, budgets:Mapping[HostKind,WeightBudget], states:tuple[RiskState,...], ledgers:tuple[ReservationLedger,...]). Thin build_binance_clock_bundle with the exact same required arguments returns it. No controller, estimator, history, metered client, source override or callbacks can be donated.

Read-only bundle properties are repository, service, exchange_time, market, metered_rest and rtt_window, with exact types in JSON. bundle.new_signed_read_client(*, credentials:ReadCredentials)->ReadClient creates a DISTINCT signer-equipped client, using actual RequestSigner and SAME transport/budgets/owner callback. Raw client remains signer=None. Credentials are explicit opaque borrowed objects, never looked up, revealed or defaulted by configuration.

## Native construction and ready barrier

Strictly own the complete original settings fields and all seven original native clock-policy fields before any public reconstruction/default repair. Store fresh nested copies, retaining legitimate stored defaults. Reject normalization of forged noncanonical origins/types. Preserve actual budget object identity (USD-M/COIN-M one pool) in a copied mapping.

Construct raw unsigned ReadClient, private invalidation cell/provider, actual repository with literal BINANCE source and that provider, then bind actual controller. Require exact controller, identity to repo.clock_source(), and captured source IS BINANCE. Build fixed read facade, native market client around same unsigned client/budgets, ONE RestRttWindow and ONE MeteredRest. Finish provider private binding once to those actual internally created objects; then mark ready and expose bundle. Direct raw market time fetch does not call exchange_now/provider recursively.

Early use, rebind or reinitialization raises RuntimeError before I/O. Malformed original input raises TypeError/ValueError; old financial InvalidCommit remains unchanged. No half bundle is returned. Constructors perform no clock/HTTP/session/open calls or awaits.

Supplied transport/Clock/budgets are BORROWED. Sync constructor does not create transport and must not asynchronously close borrowed transport on failure. Only pure in-memory objects have been allocated, so no private session needs cleanup. No bundle.aclose closes caller transport. Service owns later per-calibration sessions only; actual outer runtime lifecycle/adapter.close sharing is separately claimed later.

## Acyclic helper ownership

Concrete service is in admin composition, importing actual adapter._TimeProbe and clock_sync.RestTimeSource unchanged, plus existing MeteredRest. No copied helper or divergent source-error loop. Future adapter and marketdata consumers import ONLY new L0 port/report, never concrete admin service. Thus admin->adapter/marketdata/risk remains one-way, risk stays own+L0 and marketdata own+L0. Do not weaken AR-D-08-MD, AR-P-04-RISK or TYPE_CHECKING rules. All69 clock functions and current helpers/constructors remain byte-exact in this first additive claim.

## Fixed lifecycles, errors and reports

refresh_once/refresh_round use existing metered sync path, no new warm-up/session. calibrate_adapter uses optional kept session, actual _TimeProbe warm-up/last-error semantics, and finally close. The provider object in config stays fixed. Private ContextVar resource context checks actual provider AND owning task; an inherited child task deterministically raises RuntimeError pre-I/O, never falls back or borrows parent session. With no active round, direct controller probes use fixed standalone sync source.

A service measurement lock serializes its own methods; invalidate never waits it and publishes owner first. Helpers still time complete request/build/admit/parse. Warm-up only exists with a session and is not attempted/installed evidence. Rate warm-up raises original ExchangeReadError; nonrate error is remembered. Cancellation/cleanup reset context and close only actual owned session. Close failure propagates and never rolls back past installs or real competing controls.

Round loop uses actual sample_count/MAX_CONSECUTIVE_FAILURES/abort behavior. TimeSourceError increments failures, SampleRejectedError stays separately rejected, install resets consecutive, actual stale stops OWNER_CHANGED without rebase/retry. Partition is attempted=installed+stale_candidates+failed+rejected. Adapter no-candidate recovery uses installed+stale_candidates==0, so valid stale candidate cannot revive older warm-up error. No default-rejected catchall.

Current whole-root CAS is per probe. This API does NOT detect all changes between completed probes or promise a round-wide predecessor. Such support would need later private actual-root orchestration; public view/hash/seq cannot fill it. No contention scheduling/backoff is selected here because ClockSync is unchanged.

## Read order and proof cases

Read facade preserves owner mono->UTC projection and existing extra later UTC for corrected/signing formulas. Market floor((U+offset)/MS) remains distinct from Hub floor(U/MS)+floor(offset/MS). Both uncertainty ceiling and signer native uncertainty subtraction remain exact; signing usability grants no ENTRY permission.

A literal test can use actual provider U=10,500,001ns and serverTime10ms with unchanged mono, producing offset-1ns and uncertainty500,000ns. Then corrected=10,500,000ns, market10ms, Hub split-floor9ms, signer10ms, without raw sample import.

Other first tests cover no-I/O constructor/ready failure, exact BINANCE/controller/native associations, detached policies, actual private probe/CAS->enum, real stale/invalidation races, metered RTT once versus failed/calibration paths, distinct signed/raw clients, warm-up error distinctions, owned-task session refusal/cancel/cleanup, no rollback, unchanged helpers/import graph. Diagnostic empty books remain honest and nondurable.

Later migration still must cover actual ClockSync, HubParts, BinanceAdapter, both real admin factories and their constructor callers, including required prebuilt MeteredRest/window, no fallback estimators and explicit shutdown. Full governing sources/69 categories including P01-P18, StageA/barclock association, corrected quality UTC and final native publication clock remain missing. No ENTRY or source-authentication acceptance follows. No product edits/imports/runtime/tests/network/Git/sync/router for this draft.


Finite precision amendment before freeze: rejected probes neither increment nor reset consecutive physical failures; failure/rejected/failure/rejected/failure stops at exactly five attempts (three failed, two rejected). Successful parsed physical time adds its one RTT even if the candidate is subsequently rejected or STALE; only raw MarketRest errors record none. Calibration/warm-up remain outside that quality RTT window. Every service measurement entry checks active context before waiting its lease: inherited-child and same-task nested measurement raise RuntimeError immediately, avoiding deadlock. The provider also checks actual task identity before I/O. Read/invalidate stay independent. Initial v2 bytes are preserved under runtime-clock-bootstrap-history/v2-first.
