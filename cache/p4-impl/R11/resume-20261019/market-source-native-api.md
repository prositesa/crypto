# Finite native market/source API proposal — not adopted

The smallest complete market slice owns actual source VALUES and known controls on the SAME existing financial repository. It does not create another quality notification leaf, another repository, an optional source-aware commit or a partial ENTRY profile. Current27 clock-hook code paths are pinned in JSON and remain frozen; their checkpoint/publication must happen before any next claim.

This uses adopted `7c00b436`, state producer map `6b09c0be`, compiler `cca8d01c` and its disposition. It does not expand the claim to the missing account/guard/virtual ledger/69/prelude/engine work.

## Exact frame and private storage

The proposed L0 MarketSourceFrame has REQUIRED source, quality_policy, book_policy, listings, schedule, instruments, connections, books, series, watched, quality, legacy_verdicts, legacy_global, last_invalidation and store_epoch fields. JSON gives every field/type for OwnedListing, OwnedSchedule/Session, OwnedInstrument, OwnedConnection, OwnedBook, OwnedSeries and OwnedInvalidation, using actual existing native Listing/ContractRecord/SymbolSnapshot/ConnectionFacts/BookView/BookFacts/RestProof/Candle/CandleGap/SeriesFacts/QualityPassPublication models. L0 repeats native SeriesCoverage fields rather than importing a core type. All original missing/empty/skipped/negative values stay explicit.

The actual private Root adds _OwnedMarket(governing,observations). Governing holds actual descriptor/session/control/provenance values plus fixed private producer/predecessor identity and an actual generation. Ordinary observations hold structurally shared immutable per-row leaves with original times. Replacing an ordinary leaf does NOT imply a permission epoch. Public generation/DTO is inspection only.

Never copy/revalidate the whole700-symbol graph under the lock or on each tick. Build the changed row, new immutable map/root candidate and separate public result off-lock; reuse already-owned unchanged immutable rows. Capture returns one actual root under _publication, then performs full outward traversal/copy outside it. Frozen model shells alone are not deep immutability.

FIRST positive source installation is strict WHOLE predecessor Root CAS. That deliberately preserves existing conservative finance/clock semantics: even ordinary rooted observations can stale financial preparation without being permission changes. It may be too conservative for real traffic; no throughput or ENTRY claim. Ignoring a changed root and reinstalling an older observation child is a lost update. A later merge optimization requires separate proof.

Known real closure instead builds one fixed shell against the LATEST root, preserving latest finance/audit/cash/clock references, before fallible mirrors. No provider, codec, evaluator or arbitrary callback under the lock. Repeat/ABA controls never stale-drop, and later failures cannot restore an old favorable source.

## Required ports and real native binding

MarketSourceRead.capture()->MarketSourceFrame|None returns detached history with no time read or renewal. A future private source consumer captures market/book/clock from SAME root, never from independent ports after a hash check.

MarketSourceWriter is REQUIRED by HubParts/MarketStateStore. Positive methods are publish_listing(venue), publish_schedule(), publish_instrument(symbol), publish_book(symbol), publish_connections(), publish_series(symbol,timeframe), publish_quality(). They take selectors, not raw source frames. Each pulls actual fixed native producer values off-lock and returns PUBLISHED or STALE; no automatic retry. Malformed originals, incomplete binding and foreign-world graphs refuse before positive publication.

close_control(kind,*,symbols) is conservative only. Exact kinds in JSON cover listing/session/link/store/book/proof/series/source/legacy-quality/quality closures. It never accepts a favorable source-ready flag. Original event timing is retained when it actually exists; no backend now() call invents a fresh historical timestamp.

One PRIVATE admin native bridge holds the exact actual Hub/Store/Tracker/ScheduleKeeper/Supervisor/BookSynchroniser/Reconciler/CandleStore instances. Native construction verifies actual required classes and bound identities. No external provider, controller, callback token or copied DTO can be donated to establish lineage. Positive publication pulls only those fixed real sources.

Extend the EXISTING bundle.repository with this backend; do not instantiate a second repo for source publication. Build the required backend, construct the Hub components without source I/O, bind the actual bridge ONCE before exposure/start, verify backend/service/Clock/world identities, then expose capture. An independently constructed foreign/fake-source repository cannot be rebound through a fallback. An empty diagnostic world remains empty and grants no financial authority. Future financial application must use this SAME existing configured financial repository.

L0 ports import no core. Risk controller/storage import own package plus L0 only; concrete bridge stays admin. Marketdata imports only L0. Required constructor migration covers the eleven current Store sites plus HubParts/native admin/shared fixtures; no optional legacy constructor escape.

## Actual producer ordering

Listing is a composite source update. Actual Store descriptor change closes first, Store and Tracker update in their existing order, then UniverseRefresher publishes full original Listing plus both completed source outputs. Pulling Tracker halfway through Store.set_listing would publish mismatched versions. A standalone direct set_listing remains legal diagnostics but cannot claim complete native producer association.

Schedule retains the entire actual TradingSchedule before reducing it to active group states. Close governed coverage changes before processing/mirrors; publish full raw schedule and actual final selected/held groups afterward. A fresh stream/schedule mismatch stays recorded, not silently repaired.

Book/link/proof/bar hooks close once native code identifies actual loss/unknown/stop, before fallible repair. Immutable successful output is published after the real machine transition. Mutable connection tasks, LocalOrderBook machines, fetch queues and caches stay local machinery; their owned output values and real controls are the source.

Legacy quality pass order, splitfloor and actual hysteresis/proof side effects stay unchanged. Native Root publication pulls full original output with predecessor captured before callbacks. On Root STALE, no old source association is resurrected, even though local diagnostic history/output may have advanced. This is not a new prospective-history rollback transaction.

## Honest time and missing ENTRY support

Current quality M0 and laterU do not supply corrected judgmentUTC. Keep LegacyQualityTime judgmentUTC=None. Current REST listing/klines/top/marks/schedule/instrument-risk fetched_utc_ns are RAW HOST reads, so OwnedListing/Schedule retain HOST_UTC_UNMAPPED. Actual payload event_ms is a distinct exchange timestamp. Do not add a current offset later, stamp collection-now or reinterpret every native value as exchange-corrected UTC.

This first concrete market claim owns full original values/control yet keeps any source consumer increase requiring those absent corrected timestamps CLOSED. A new prospective quality transaction would need separately adopted native bracket, raw facts and hysteresis/proof predecessor/result, actual evaluation horizon and delay/range proof. None is fabricated here.

Likewise the common virtual ledger, actual account/reconciliation/working/limits/consent/guard/ceiling/authorization/outcome/P-prelude producers remain missing. Complete compiler/StageA upperceil association, mandatory actual same-commit source/certificate consumer, real dispatch/recheck/lifecycle/durability/fullR11 are not claimed. Historical exact duplicate-first and genuine minimal reduction bypass stay unchanged.

## One proposed claim and proof set

JSON names fifteen exact source paths: two new L0/risk source modules, memory_store, state/publisher/session, universe/refresh, supervisor/book_sync/reconcile, candle_store/candle_keeper, and admin clock_service/market_real_wiring. All relevant actual writers join ONE claim; implementing only the Root field or leaf backend is not completion.

Proposed new tests are test_market_source.py and test_owned_source_values.py plus explicit existing constructor/fixture migrations. Proofs use real native producers and a configured financial book, oneRoot captures, financial/source A→B→A races, per-row structural sharing/original timestamp preservation, aliases/malformed originals, real empty-affected disconnect/session/book/proof/bar closures with mirror failure, legal partial legacy behavior with unavailable source association, truthful unmapped time and no fabricated ENTRY, exact historical retry and valid reducing bypass. No runtime, tests, product code, Git, sync or router action was performed for this proposal.


Revision 2: concrete native composition, first-close quality, nullable candles

The first73fa/c3cd pair is preserved byte-for-byte in market-source-native-history. This revision is still NOT ADOPTED and authorizes no product edits. It names build_binance_market_source(bundle)->BinanceMarketSource in NEW admin/ctl/market_source.py, with required .writer/.reader and one-time .bind(hub). The factory uses the existing bundle.repository; HubParts.source_writer and MarketStateStore(...,source_writer=...) are required. No new public MarketView method, optional legacy backend, raw-frame install or alternate financial repository appears. A separate new admin module replaces the proposed clock_service modification, keeping the source claim at fifteen paths.

Root selected the safe quality order: native begin closes the previous quality association on the latest SAME Root BEFORE any clock/provider/copy/user callback, returning an internal pass tied to that exact closed Root. A failure constructing that small Root shell is a failed begin, and cannot be described as successful closure. Existing Phase3 evaluation/read/hysteresis/proof order then runs unchanged. Its actual Store writer privately stages the strict owned complete candidate; the argument-free native pass.publish reads only this actual producer candidate and attempts wholeRoot CAS. All bridge/copy/validation callbacks finish before the prebuilt legacy pointer swap; there is no post-local-commit native notification gap. Native failure, cancellation or STALE after begin leaves association absent, even if ordinary diagnostic/history output advanced. Existing PassResult actual stored-object identity stays intact.

This introduces NO all-symbols-GREEN criterion. EXCLUDED, LISTING_UNKNOWN, negative verdicts and older InputVerdict.since_mono are legitimate complete original results. QUALITY_CLOSED clears the previous producer association; it is not a new financial gate. A structurally associated negative result remains negative. Consumers must not substitute favorable legacy values for a missing native quality association.

Every positive native operation captures the actual Root before any getter/serializer callback. Heavy producer reads and strict copying occur outside the publication lock. Native completed row identities and composite operation state are checked after callback-capable work. Listing completion belongs after both actual Store and Tracker updates; a midpoint cannot be called complete. Known governed mutations close Root before local changes, while completed ordinary observations can conservatively stale strict wholeRoot work without inventing a governing permission epoch per tick. This proves owned point provenance, not simultaneous exchange observations.

Actual candle composition is narrower than the first draft assumed. MarketHub._assemble_candles736–770 creates native CandleStore+Keeper only with HubConfig.history, after the publisher and before Hub exposure. With no history they are None. Arbitrary parts.candles remains a legal diagnostic CandleFactsSource, never actual closed-bar lineage. The frame therefore adds required series_source ABSENT/NATIVE/DIAGNOSTIC_ONLY so an empty tuple cannot fake complete bars. Native binding checks the internal Store/Keeper, same configured Clock/exchange source, actual Hub source identity and ONE retained on_kline bound-handler object.

Public set_candle_source and set_kline_handler remain diagnostic-compatible but publish latest-root source/series closure BEFORE mirror assignment. An argument-free native publish_candle_binding may restore only the already internally-created native store with exact original keeper/source/retained-handler identity. An external same-class CandleStore donation remains diagnostic. No existing API constructs a new internal candle store after Hub construction; this revision invents none. A future actual replacement factory must join the native close-first path. The market_history529–559 bootstrap store is command-local and never attached to Hub, so it is explicitly excluded.

Recorder's source-only constructor inventory86ea covers Store11 and HubParts4/minimum12 existing test paths; its proposed16 test paths add four native/backend modules/fixture. Root must settle and adopt the exact staged quality/capture semantics before a new source claim. Corrected quality judgmentUTC remains unavailable, REST host stamps remain unmapped, and complete69/account/state-prelude/actual ENTRY/durable/runtime acceptance remains outside this market-values claim.
