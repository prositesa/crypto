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
