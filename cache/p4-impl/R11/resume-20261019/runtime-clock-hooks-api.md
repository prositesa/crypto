# One future clock-hook migration — cache proposal only

Current437e/e5ede component remains frozen. This proposes ONE coherent next claim over the eleven exact source paths and the thirty existing constructor/helper sites listed in JSON. No source/runtime action is authorized by this note.

Root selected stale behavior: existing 5,10,20,40,60-second backoff, separate stale counter, no physical-error/install credit or immediate retry. For the NEW single STALE branch the anchor is completion mono; retaining old start mono could consume the delay during a long await. Original single physical-error/rejection anchors stay unchanged. A round with earlier installs followed by stale retains those historical installs, but ALWAYS backoffs and never advances last successful-round time.

## Required interfaces and real identity

ClockSync requires (clock_service, lag, clock, waiter, *, probe_interval_s); no estimator/rest/source fallback. measure_now returns OwnedClockRound. Add stale_candidates to copied counters; samples_accepted means actual installs. Private scheduling failure streak includes unsuccessful stale attempts, while public probe_failures remains physical TimeSourceError only.

HubParts replaces estimator with required L0 service and requires already-built MeteredRest. Add a read-only MeteredRest.window accessor, leaving timing/error bodies exact. Hub takes self._rest=parts.rest and self._rtt=parts.rest.window; no second wrapper/window. Actual native wiring supplies bundle.metered_rest and service from SAME bundle. Typed parts alone are no source-authentication certificate.

Adapter requires (settings, transport, clock, *, read_client, clock_service); no optional estimator/default/credentials/budget construction. Bundle adds new_adapter(*, credentials:ReadCredentials|None) with REQUIRED explicit nullable argument and uses its own private settings/Clock/transport plus raw client for None or distinct actual signed-client factory. No external client/service donation is added to native bundle.

Native ReadClient.require_clock_binding inspects ACTUAL stored settings identity, transport identity, refusal-handler identity and actual signer time-source identity. Native RequestSigner.require_time_source compares its actual stored source to the reader, without revealing keys or signing. Reject wrong exact classes/bindings before any request. Native factory passes its OWN settings object, avoiding mere numeric/model equality on a forged donor.

L0 service adds a stable clock_refused callable property. Capture ONE handler=cell.invalidate during bundle construction and reuse that same bound-method OBJECT in raw client, signed client and service property. Fresh property access to cell.invalidate creates another bound-method object and cannot be compared by IS. This handler is the function actually invoked, not a token/hash standing in for producer values.

Adapter delegates calibration/estimate/corrected/signing reads to required service/facade. Keep _TimeProbe body where it is because admin imports it. Keep RestTimeSource in ClockSync unchanged for admin use. Both consumers import only L0, never concrete admin, so no new cycle or forbidden marketdata->risk edge.

The ExchangeNow helper takes OwnedExchangeTime instead of mutable estimator with its existing sum-floor/ceil body unchanged. Hub retains legacy split-floor. Nine helper callsites migrate to this L0 reader helper. Real owned measurements cover Q-1,Q,Q+1,147Q-1 (Q=1000000ns/ms), with actual minimum500000ns rounding to1ms. Native quantization cannot generate historical literal1ns uncertainty: ONLY that pure ceil unit may use an explicitly UNTRUSTED READONLY L0 arithmetic reader. It grants no source authority, installs no owner candidate and donates no raw sample; do not call it an actual measurement.

## Preserve the actual market policy before resources

Old market runtime uses config.clock_policy, which may validly differ from read.clock_policy. Add the pure admin helper effective_binance_clock_settings(settings:BinanceReadSettings, *, clock_policy:ClockOffsetPolicy)->BinanceReadSettings. Existing _settings validates and detaches the COMPLETE ORIGINAL read settings, including its original nested read policy; _copy_clock_policy validates and detaches the COMPLETE ORIGINAL config policy. Each original must pass native full-field validation before its own normalizing reconstruction. Only after BOTH validations succeed, construct fresh effective settings from validated detached values with copied config policy. Do not overwrite the read policy before validating it, model_dump/model_copy malformed originals to repair them, reject valid policy differences, or change origin/budget/numeric settings.

BinanceMarketWiring calls this helper in its constructor or before BOTH create_transport and create_stream_transport. Native bundle receives those effective settings, so config remains authoritative. Tests must prove valid-different policies use config, corruption or paired missing-default erasure in EITHER original policy fails before either factory, and all non-policy values remain identical. Normal complete stored defaults remain legitimate. Same eleven source paths; no new owner/profile/fallback or source authority.

## Counters, invalidation and lifetime

Single installed increments installs only and resets schedule streak. Physical source/rejection errors retain their own counters and existing schedule anchors. STALE increments stale_candidates only and schedules from completion. Round counters add the exact report partition; rounds_without_sample means zero installs, not zero physical candidates. OWNER_CHANGED takes precedence over success even with prior installs.

ClockSync.invalidate publishes owner FIRST, then clears lag and scheduler mirrors. In public Hub.invalidate_all, call it immediately AFTER successful store.invalidate_all(reason), BEFORE epoch_handled, restart_books, fresh monotonic reads or mirrors. Empty reason still fails in store before any clock control. In _maintain changed-epoch branch call it BEFORE epoch_handled and mirrors. Remove the clock call from _after_invalidation entirely: that helper is mirrors-only, with no flag/token; happy path invalidates once. Later mirror failure never restores root; a later detected control event may conservatively invalidate again. Test restart_books failure, changed-epoch mirror failure and empty reason directly. This does not make all source changes atomic together. The actual read-client refusal handler invalidates owner immediately; its cached lag mirror may still update on the existing regular tick, as today. No cached lag value grants ENTRY. Later mirror/cleanup error cannot roll back root.

Current standalone admin public/read builders each create transport and one native bundle, then transfer sole close responsibility to returned adapter; adapter.close keeps original idempotent close. Existing market runtime constructs no adapter and remains sole HTTP/stream lifetime owner, with hub->streams->HTTP teardown. Bundle/service still borrow HTTP. Do not invent optional close/owner modes. A future combined financial app sharing Hub+adapter still needs one aggregate lifecycle; this claim does not create or claim it.

## Thirty sites and meaningful tests

JSON includes the immutable76ca inventory verbatim:14Adapter,3ClockSync,4HubParts,9helper calls. All old negatives must receive valid new collaborators before exercising their original error. Budget negatives/default ownership move to native bundle/default_budgets checks, preserving actual limits/pool assertions instead of passing from missing required args.

ClockSync tests use real native bundle or actual production owned-provider components with actual MemoryRiskRepository/probe/CAS, not fake round reports. Create stale through real book/invalidation during physical await. Test long-await completion-anchored delay; mixed installed+stale credit without success timestamp; exact stable client callback/source identities; owner invalidation despite mirror failure; current floor/signing/error/RTT behavior.

Legacy Hub FakeRest facts can remain fixture inputs behind one actual metered pair with actual production owned-provider/service components. Such a controlled fixture is not native runtime bootstrap authority. Review its complete graph before claim/freeze; separate real admin wiring tests prove actual closed native identities. Do not add a production donor/fallback to preserve a fixture.

All11source paths and exact affected fixture files require one claim before implementation. Source/static/import/architecture and affected runtime modules run only after freeze; unchanged69-clock/StageA/purecash catalogues are not repeated routinely. Full source-owner/qualityUTC/69+prelude/final native association and current ENTRY remain absent after this limited migration. No product code or tests were run for this draft.

